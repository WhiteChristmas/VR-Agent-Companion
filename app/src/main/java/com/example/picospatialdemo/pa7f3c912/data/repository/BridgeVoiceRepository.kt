package com.example.picospatialdemo.pa7f3c912.data.repository

import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.domain.model.PetMood
import com.example.picospatialdemo.pa7f3c912.domain.model.SpeakerRole
import com.example.picospatialdemo.pa7f3c912.domain.model.VoiceBridgeEvent
import com.example.picospatialdemo.pa7f3c912.platform.VoiceAudioEngine
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.asSharedFlow
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import org.json.JSONArray
import java.net.SocketTimeoutException
import java.util.concurrent.TimeUnit

/**
 * WebSocket implementation of [VoiceAgentRepository] talking to `bridge/server.py`
 * and delegating PCM capture/playback to [VoiceAudioEngine].
 */
class BridgeVoiceRepository(
    private val audioEngine: VoiceAudioEngine = VoiceAudioEngine(),
    private val pairingStore: PairingStore = InMemoryPairingStore(),
) : VoiceAgentRepository {

    private val recovery = TaskRecovery()
    private val httpClient = OkHttpClient.Builder()
        .connectTimeout(6, TimeUnit.SECONDS)
        // Bound a silent HTTP upgrade. OkHttp clears the read timeout after switching to WebSocket.
        .readTimeout(6, TimeUnit.SECONDS)
        .pingInterval(20, TimeUnit.SECONDS)
        .build()

    private val _events = MutableSharedFlow<VoiceBridgeEvent>(extraBufferCapacity = 128)
    override val events: Flow<VoiceBridgeEvent> = _events.asSharedFlow()

    @Volatile
    private var webSocket: WebSocket? = null

    @Volatile
    private var currentUrl: String? = null

    @Volatile
    private var muted = false

    override fun isPaired(serverAddress: String): Boolean {
        val url = normalizeWebSocketUrl(serverAddress) ?: return false
        return pairingStore.get(url) != null
    }

    override fun unpair(serverAddress: String) {
        val url = normalizeWebSocketUrl(serverAddress) ?: return
        pairingStore.remove(url)
        if (currentUrl == url) recovery.select(null)
        _events.tryEmit(VoiceBridgeEvent.PairingState(paired = false, code = ""))
    }

    override fun connect(serverAddress: String) {
        val url = normalizeWebSocketUrl(serverAddress)
        if (url == null) {
            _events.tryEmit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "电脑地址无效，请在连接设置中修改。"))
            return
        }

        disconnectInternal(emitDisconnected = false)
        currentUrl = url
        recovery.select(url)
        _events.tryEmit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTING, "正在连接电脑…"))

        val request = Request.Builder().url(url).build()
        webSocket = httpClient.newWebSocket(
            request,
            object : WebSocketListener() {
                override fun onOpen(webSocket: WebSocket, response: Response) {
                    if (webSocket !== this@BridgeVoiceRepository.webSocket) return
                    retryVoice()
                }

                override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
                    if (webSocket !== this@BridgeVoiceRepository.webSocket) return
                    audioEngine.playPcmChunk(bytes.toByteArray())
                }

                override fun onMessage(webSocket: WebSocket, text: String) {
                    if (webSocket !== this@BridgeVoiceRepository.webSocket) return
                    handleJsonMessage(text)
                }

                override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                    webSocket.close(1000, null)
                }

                override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                    if (webSocket !== this@BridgeVoiceRepository.webSocket) return
                    audioEngine.stop()
                    this@BridgeVoiceRepository.webSocket = null
                    _events.tryEmit(
                        VoiceBridgeEvent.Status(
                            ConnectionPhase.DISCONNECTED,
                            reason.ifBlank { "Disconnected (code $code)" },
                        ),
                    )
                }

                override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                    if (webSocket !== this@BridgeVoiceRepository.webSocket) return
                    audioEngine.stop()
                    this@BridgeVoiceRepository.webSocket = null
                    _events.tryEmit(
                        VoiceBridgeEvent.Status(
                            ConnectionPhase.ERROR,
                            if (t is SocketTimeoutException) {
                                "电脑连接超时，请检查端口和语音服务是否正常。"
                            } else {
                                "电脑连接失败，请确认语音服务已启动，并检查地址和网络。"
                            },
                        ),
                    )
                }
            },
        )
    }

    @Volatile private var character = "naiwa"

    override fun changeRole(id: String) {
        character = id
        webSocket?.send(JSONObject().put("type", "character").put("id", id).toString())
    }

    override fun retryVoice() {
        val cred = currentUrl?.let { pairingStore.get(it) }
        val start = JSONObject()
            .put("type", "start")
            .put("thinking_level", "low")
            .put("character", character)
            .put("device_id", pairingStore.deviceId)
            .put("device_name", pairingStore.deviceName)
        if (cred != null) {
            start.put("token", cred.token)
            val pending = recovery.snapshot()
            if (pending.isNotEmpty()) start.put("resume_tasks", JSONArray(pending))
            val consoles = recovery.consoles()
            if (consoles.isNotEmpty()) start.put("resume_consoles", JSONArray(consoles))
        }
        webSocket?.send(start.toString())
    }

    private fun startAudio(socket: WebSocket, audioInput: Boolean) {
        audioEngine.setMuted(muted)
        audioEngine.start(
            audioInput = audioInput,
            onMicChunk = { chunk ->
                if (!muted && webSocket === socket) socket.send(chunk.toByteString())
            },
            onError = { err -> _events.tryEmit(VoiceBridgeEvent.Transcript(SpeakerRole.SYSTEM, err)) },
        )
    }

    override fun disconnect() {
        disconnectInternal(emitDisconnected = true)
    }

    private fun disconnectInternal(emitDisconnected: Boolean) {
        val ws = webSocket
        webSocket = null
        if (emitDisconnected) {
            currentUrl = null
            recovery.select(null)
        }
        if (ws != null) {
            runCatching { ws.send(JSONObject().put("type", "stop").toString()) }
            runCatching { ws.close(1000, "User disconnected") }
        }
        audioEngine.stop()
        if (emitDisconnected) {
            _events.tryEmit(VoiceBridgeEvent.Status(ConnectionPhase.DISCONNECTED, "Disconnected"))
        }
    }

    override fun setMuted(muted: Boolean) {
        this.muted = muted
        audioEngine.setMuted(muted)
        webSocket?.send(JSONObject().put("type", "mute").put("muted", muted).toString())
    }

    override fun speechLevel() = audioEngine.speechLevel()

    override fun sendImage(question: String, jpeg: String): Boolean =
        webSocket?.send(JSONObject().put("type", "image").put("question", question)
            .put("jpeg", jpeg).toString()) == true

    override fun requestConsole(id: String, mode: String, version: Long, cancel: Boolean): Boolean =
        webSocket?.send(JSONObject().put("type", if (cancel) "cli_cancel" else "cli_read")
            .put("id", id).put("mode", mode).put("version", version).toString()) == true

    override fun clearConsoleHistory() = recovery.clearConsoles()

    override fun sendText(text: String): Boolean {
        val trimmed = text.trim()
        if (trimmed.isEmpty()) return false
        return webSocket?.send(JSONObject().put("type", "text").put("text", trimmed).toString()) == true
    }

    override fun release() {
        disconnectInternal(emitDisconnected = false)
        httpClient.dispatcher.executorService.shutdown()
    }

    private fun handleJsonMessage(raw: String) {
        val json = runCatching { JSONObject(raw) }.getOrNull() ?: return
        when (json.optString("type")) {
            "status" -> {
                val state = json.optString("state")
                val detail = json.optString("detail")
                val phase = when (state) {
                    "connected", "listening", "thinking", "idle", "muted" -> ConnectionPhase.CONNECTED
                    "ready", "connecting" -> ConnectionPhase.VOICE_CONNECTING
                    "voice_error" -> ConnectionPhase.VOICE_ERROR
                    "error" -> ConnectionPhase.ERROR
                    else -> ConnectionPhase.DISCONNECTED
                }
                when (phase) {
                    ConnectionPhase.ERROR, ConnectionPhase.DISCONNECTED -> disconnectInternal(emitDisconnected = false)
                    ConnectionPhase.VOICE_CONNECTING, ConnectionPhase.VOICE_ERROR -> audioEngine.stop()
                    ConnectionPhase.CONNECTED -> if (state == "connected") {
                        val input = json.optBoolean("audio_input", true)
                        if (json.has("audio_input")) _events.tryEmit(VoiceBridgeEvent.AgentReady(input, json.optString("vision_model")))
                        webSocket?.let { startAudio(it, input) }
                    }
                    ConnectionPhase.CONNECTING, ConnectionPhase.PAIRING -> Unit
                }
                _events.tryEmit(VoiceBridgeEvent.Status(phase, detail, agentBusy = state == "thinking"))
            }

            "pair_status" -> {
                val state = json.optString("state")
                val detail = json.optString("detail")
                when (state) {
                    "required" -> {
                        val req = JSONObject()
                            .put("type", "pair_request")
                            .put("device_id", pairingStore.deviceId)
                            .put("device_name", pairingStore.deviceName)
                        webSocket?.send(req.toString())
                        _events.tryEmit(
                            VoiceBridgeEvent.Status(
                                ConnectionPhase.PAIRING,
                                detail.ifBlank { "正在请求电脑确认配对…" },
                            ),
                        )
                    }
                    "pending" -> {
                        val code = json.optString("code")
                        _events.tryEmit(VoiceBridgeEvent.PairingState(paired = false, code = code))
                        _events.tryEmit(
                            VoiceBridgeEvent.Status(
                                ConnectionPhase.PAIRING,
                                detail.ifBlank { "配对码 $code · 请在 Windows 控制中心确认" },
                            ),
                        )
                    }
                    "paired" -> {
                        val token = json.optString("token")
                        val hostId = json.optString("host_id")
                        val url = currentUrl
                        if (token.isNotBlank() && url != null) {
                            pairingStore.save(url, PairedCredential(token = token, hostId = hostId))
                            _events.tryEmit(VoiceBridgeEvent.PairingState(paired = true, code = ""))
                            _events.tryEmit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTING, "配对成功，正在连接会话…"))
                            retryVoice()
                        } else {
                            disconnectInternal(emitDisconnected = false)
                            _events.tryEmit(VoiceBridgeEvent.PairingState(paired = false, code = ""))
                            _events.tryEmit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "配对凭据无效，请重试。", stopRetry = true))
                        }
                    }
                    "revoked" -> {
                        currentUrl?.let { pairingStore.remove(it) }
                        recovery.select(null)
                        disconnectInternal(emitDisconnected = false)
                        _events.tryEmit(VoiceBridgeEvent.PairingState(paired = false, code = ""))
                        _events.tryEmit(
                            VoiceBridgeEvent.Status(
                                ConnectionPhase.ERROR,
                                detail.ifBlank { "此设备配对已失效或已被电脑撤销，请重新配对。" },
                                stopRetry = true,
                            ),
                        )
                    }
                    "rejected", "expired", "busy", "unavailable", "invalid" -> {
                        disconnectInternal(emitDisconnected = false)
                        _events.tryEmit(VoiceBridgeEvent.PairingState(paired = false, code = ""))
                        _events.tryEmit(
                            VoiceBridgeEvent.Status(
                                ConnectionPhase.ERROR,
                                detail.ifBlank { "配对未完成，请重试。" },
                                stopRetry = true,
                            ),
                        )
                    }
                }
            }

            "transcript" -> {
                val role = when (json.optString("role")) {
                    "user" -> SpeakerRole.USER
                    "agent" -> SpeakerRole.AGENT
                    else -> SpeakerRole.SYSTEM
                }
                val text = json.optString("text")
                if (text.isNotBlank()) {
                    _events.tryEmit(VoiceBridgeEvent.Transcript(role, text))
                }
            }

            "cli" -> _events.tryEmit(VoiceBridgeEvent.CliPage(
                json.optString("id"), json.optString("mode"), json.optLong("version", -2),
                json.optString("text").takeLast(140_000),
            ))

            "console_access" -> {
                fun ids(key: String): Set<String> {
                    val array = json.optJSONArray(key) ?: return emptySet()
                    return (0 until minOf(array.length(), 30)).map { array.optString(it) }.toSet()
                }
                val requested = ids("requested").intersect(recovery.consoles().toSet())
                val available = ids("available").intersect(requested)
                recovery.retainConsoles(requested, available)
                _events.tryEmit(VoiceBridgeEvent.ConsoleAccess(requested, available))
            }
            "tool" -> {
                recovery.observe(json.optString("name"), json.optString("id"), json.optString("status"), json.optBoolean("cli"))
                _events.tryEmit(
                    VoiceBridgeEvent.ToolUpdate(
                        name = json.optString("name"),
                        status = json.optString("status"),
                        summary = json.optString("summary"),
                        callId = json.optString("id"),
                        cli = json.optBoolean("cli"),
                    ),
                )
            }

            "pet" -> _events.tryEmit(VoiceBridgeEvent.Pet(
                PetMood.fromWire(json.optString("state")),
                json.optString("action").takeIf { it.isNotBlank() },
            ))

            "interrupt" -> audioEngine.clearPlayback()
        }
    }

    companion object {
        internal fun normalizeWebSocketUrl(raw: String): String? {
            val trimmed = raw.trim()
            if (trimmed.isEmpty()) return null
            val address = when {
                trimmed.startsWith("ws://") || trimmed.startsWith("wss://") -> trimmed
                "://" in trimmed -> return null
                else -> "ws://$trimmed"
            }
            val authority = address.substringAfter("://").substringBefore('/')
            if (authority.isBlank() || authority.endsWith(':') || address.any { it.isWhitespace() }) return null
            val parsed = address.replaceFirst("ws", "http").toHttpUrlOrNull() ?: return null
            if (parsed.username.isNotEmpty() || parsed.password.isNotEmpty()) return null
            return address
        }
    }
}
