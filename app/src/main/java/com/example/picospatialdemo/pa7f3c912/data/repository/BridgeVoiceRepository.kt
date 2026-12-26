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
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

/**
 * WebSocket implementation of [VoiceAgentRepository] talking to `bridge/server.py`
 * and delegating PCM capture/playback to [VoiceAudioEngine].
 */
internal class AudioTurnGuard {
    @Volatile var currentTurnId: Long = 0L
        private set
    private var blockedUpToTurn: Long = -1L
    private var turnStartNs: Long = 0L
    private var firstChunkAcked: Boolean = true

    @Synchronized fun onTurnStart(turnId: Long, nowNs: Long) {
        if (turnId <= blockedUpToTurn || turnId <= currentTurnId) return
        currentTurnId = turnId
        turnStartNs = nowNs
        firstChunkAcked = false
    }

    @Synchronized fun onInterrupt(turnId: Long) {
        if (turnId >= blockedUpToTurn) blockedUpToTurn = turnId
        if (currentTurnId <= blockedUpToTurn) firstChunkAcked = true
    }

    @Synchronized fun isCurrent(id: Long): Boolean =
        id == currentTurnId && id > blockedUpToTurn && id > 0

    @Synchronized fun reset() {
        currentTurnId = 0L
        blockedUpToTurn = -1L
        turnStartNs = 0L
        firstChunkAcked = true
    }

    /**
     * Returns `-1L` to drop a stale frame, `>= 0L` (ms delay) for the first accepted frame
     * of a new turn (to send `playback_ack`), or `null` for subsequent frames in the same turn.
     */
    @Synchronized fun acceptAudioChunk(nowNs: Long): Long? {
        if (currentTurnId > 0L && currentTurnId <= blockedUpToTurn) return -1L
        if (currentTurnId > 0L && !firstChunkAcked) {
            firstChunkAcked = true
            return ((nowNs - turnStartNs) / 1_000_000L).coerceAtLeast(0L)
        }
        return null
    }
}

/**
 * Isolates [AudioTurnGuard] per connection identity so late frames, interrupts,
 * or closes from an older socket never affect the active connection.
 */
internal class ConnectionAudioRouter<T : Any> {
    @Volatile private var activeConnection: T? = null
    @Volatile private var activeGuard: AudioTurnGuard = AudioTurnGuard()

    @Synchronized fun activate(connection: T): AudioTurnGuard {
        activeConnection = connection
        val guard = AudioTurnGuard()
        activeGuard = guard
        return guard
    }

    @Synchronized fun deactivate(connection: T? = null): Boolean {
        if (connection != null && activeConnection !== connection) return false
        activeConnection = null
        activeGuard = AudioTurnGuard()
        return true
    }

    @Synchronized fun isActive(connection: T): Boolean = activeConnection === connection

    @Synchronized fun isCurrent(connection: T, turnId: Long): Boolean =
        activeConnection === connection && activeGuard.isCurrent(turnId)

    @Synchronized fun onTurnStart(connection: T, turnId: Long, nowNs: Long): Boolean {
        if (activeConnection !== connection) return false
        activeGuard.onTurnStart(turnId, nowNs)
        return true
    }

    @Synchronized fun onInterrupt(connection: T, turnId: Long): Boolean {
        if (activeConnection !== connection) return false
        if (turnId > 0 && turnId < activeGuard.currentTurnId) return false
        activeGuard.onInterrupt(turnId)
        return true
    }

    /**
     * Returns `Pair(turnId, delayMs)` to start tracking the first chunk,
     * `null` to play a subsequent chunk, or `Pair(-1L, -1L)` to drop stale/foreign audio.
     */
    @Synchronized fun onAudioChunk(connection: T, nowNs: Long): Pair<Long, Long>? {
        if (activeConnection !== connection) return -1L to -1L
        val delay = activeGuard.acceptAudioChunk(nowNs) ?: return null
        if (delay == -1L) return -1L to -1L
        return activeGuard.currentTurnId to delay
    }
}

class BridgeVoiceRepository(
    private val audioEngine: VoiceAudioEngine = VoiceAudioEngine(),
    private val pairingStore: PairingStore = InMemoryPairingStore(),
) : VoiceAgentRepository {

    private val recovery = TaskRecovery()
    private val connectionLock = Any()
    private val audioRouter = ConnectionAudioRouter<WebSocket>()
    private val httpClient = OkHttpClient.Builder()
        .followRedirects(false)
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
    private var peerCertFingerprint: String = ""

    @Volatile
    private var expectedHostId: String = ""

    @Volatile
    private var expectedFingerprint: String = ""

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
            _events.tryEmit(VoiceBridgeEvent.Status(ConnectionPhase.ERROR, "请检查电脑地址，局域网请使用 wss:// 或直接填写 IP 和端口。"))
            return
        }

        disconnectInternal(emitDisconnected = false)
        val savedCred = pairingStore.get(url)?.takeIf { !url.startsWith("wss://") || it.certFingerprint.isNotBlank() }
        if (savedCred != null && savedCred.certFingerprint.isNotBlank() && url.startsWith("ws://")) {
            _events.tryEmit(
                VoiceBridgeEvent.Status(
                    ConnectionPhase.ERROR,
                    "此电脑已绑定加密身份，拒绝降级为明文连接。",
                    stopRetry = true,
                ),
            )
            return
        }
        currentUrl = url
        peerCertFingerprint = ""
        expectedHostId = savedCred?.hostId.orEmpty()
        expectedFingerprint = savedCred?.certFingerprint.orEmpty()
        recovery.select(url)
        _events.tryEmit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTING, "正在连接电脑…"))

        // Keep the presented leaf local to this handshake. A late connection must
        // never overwrite the active socket's pin.
        var handshakeFingerprint = ""
        val client = if (url.startsWith("wss://")) {
            buildPinnedClient(httpClient, expectedFingerprint) { handshakeFingerprint = it }
        } else {
            httpClient
        }
        val request = Request.Builder().url(url).build()
        synchronized(connectionLock) {
            val socket = client.newWebSocket(
                request,
                object : WebSocketListener() {
                    override fun onOpen(webSocket: WebSocket, response: Response) {
                        synchronized(connectionLock) {
                            if (!audioRouter.isActive(webSocket)) return
                            peerCertFingerprint = handshakeFingerprint
                            retryVoice()
                        }
                    }

                    override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
                        val receivedNs = System.nanoTime()
                        val first = audioRouter.onAudioChunk(webSocket, receivedNs)
                        if (first == null) {
                            audioEngine.playPcmChunk(bytes.toByteArray(), receivedNs)
                        } else if (first.first > 0L) {
                            val (turnId, receiveMs) = first
                            audioEngine.playPcmChunk(bytes.toByteArray(), receivedNs) { timing ->
                                if (audioRouter.isCurrent(webSocket, turnId)) {
                                    webSocket.send(
                                        JSONObject().put("type", "playback_ack")
                                            .put("turn_id", turnId)
                                            .put("source", "audio_track")
                                            .put("receive_ms", receiveMs)
                                            .put("write_ms", receiveMs + timing.writeMs)
                                            .put("play_delay_ms", receiveMs + timing.playbackMs)
                                            .toString(),
                                    )
                                }
                            }
                        }
                    }

                    override fun onMessage(webSocket: WebSocket, text: String) {
                        if (!audioRouter.isActive(webSocket)) return
                        handleJsonMessage(webSocket, text)
                    }

                    override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                        if (!audioRouter.isActive(webSocket)) return
                        webSocket.close(1000, null)
                    }

                    override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                        val closedActive = synchronized(connectionLock) {
                            if (!audioRouter.deactivate(webSocket)) false
                            else {
                                this@BridgeVoiceRepository.webSocket = null
                                true
                            }
                        }
                        if (!closedActive) return
                        audioEngine.stop()
                        _events.tryEmit(
                            VoiceBridgeEvent.Status(
                                ConnectionPhase.DISCONNECTED,
                                reason.ifBlank { "Disconnected (code $code)" },
                            ),
                        )
                    }

                    override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                        val failedActive = synchronized(connectionLock) {
                            if (!audioRouter.deactivate(webSocket)) false
                            else {
                                this@BridgeVoiceRepository.webSocket = null
                                true
                            }
                        }
                        if (!failedActive) return
                        audioEngine.stop()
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
            webSocket = socket
            audioRouter.activate(socket)
        }
    }

    @Volatile private var character = "naiwa"

    @Volatile private var readyForMotion = false
    @Volatile private var motionClips: Set<String> = emptySet()

    override fun reportMotion(id: String, clips: Set<String>) {
        if (character != id || motionClips == clips) return
        motionClips = clips.toSet()
        if (!readyForMotion) return
        webSocket?.send(JSONObject().put("type", "avatar_motion").put("id", id)
            .put("clips", JSONArray(motionClips)).toString())
    }

    override fun changeRole(id: String) {
        if (character != id) motionClips = emptySet()
        character = id
        if (!readyForMotion) return
        webSocket?.send(JSONObject().put("type", "character").put("id", id).put("clips", JSONArray(motionClips)).toString())
    }

    override fun restOpportunity() {
        webSocket?.send(JSONObject().put("type", "rest_opportunity").put("available", true).toString())
    }

    override fun retryVoice() {
        val cred = currentUrl?.let { pairingStore.get(it) }
        val start = JSONObject()
            .put("type", "start")
            .put("thinking_level", "low")
            .put("character", character)
            .put("clips", JSONArray(motionClips))
            .put("device_id", pairingStore.deviceId)
            .put("device_name", pairingStore.deviceName)
        if (cred != null && (currentUrl?.startsWith("ws://") == true ||
                (peerCertFingerprint.isNotBlank() && cred.certFingerprint.equals(peerCertFingerprint, ignoreCase = true)))) {
            start.put("token", cred.token)
        }
        // Do NOT attach task IDs before the server proves host identity in `status: connected`.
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
        val ws = synchronized(connectionLock) {
            readyForMotion = false
            val prev = webSocket
            webSocket = null
            audioRouter.deactivate()
            prev
        }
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

    private fun handleJsonMessage(socket: WebSocket, raw: String) {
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
                        val serverHostId = json.optString("host_id")
                        if ((expectedHostId.isNotBlank() && serverHostId != expectedHostId) ||
                            (currentUrl?.startsWith("wss://") == true && (expectedHostId.isBlank() || peerCertFingerprint.isBlank()))) {
                            disconnectInternal(emitDisconnected = false)
                            _events.tryEmit(
                                VoiceBridgeEvent.Status(
                                    ConnectionPhase.ERROR,
                                    "电脑身份校验失败，已阻止恢复任务。",
                                    stopRetry = true,
                                ),
                            )
                            return
                        }
                        if (recovery.verifyHost(serverHostId, peerCertFingerprint)) {
                            val pending = recovery.snapshot()
                            val consoles = recovery.consoles()
                            if (pending.isNotEmpty() || consoles.isNotEmpty()) {
                                val resume = JSONObject().put("type", "resume_session")
                                if (pending.isNotEmpty()) resume.put("resume_tasks", JSONArray(pending))
                                if (consoles.isNotEmpty()) resume.put("resume_consoles", JSONArray(consoles))
                                socket.send(resume.toString())
                            }
                        } else if (recovery.switchHost(serverHostId, peerCertFingerprint)) {
                            _events.tryEmit(
                                VoiceBridgeEvent.Transcript(
                                    SpeakerRole.SYSTEM,
                                    "检测到不同电脑，未发送上一台电脑的任务 ID。",
                                ),
                            )
                        }
                        // The role or model may have changed while the user was pairing.
                        if (json.has("audio_input") && !readyForMotion) {
                            readyForMotion = true
                            changeRole(character)
                        }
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
                        val fingerprint = peerCertFingerprint.take(16).uppercase().chunked(4).joinToString(":")
                        val prompt = if (fingerprint.isBlank()) detail.ifBlank { "配对码 $code · 请在 Windows 控制中心确认" }
                            else "配对码 $code · 电脑指纹 $fingerprint"
                        _events.tryEmit(VoiceBridgeEvent.PairingState(paired = false, code = code))
                        _events.tryEmit(
                            VoiceBridgeEvent.Status(
                                ConnectionPhase.PAIRING,
                                prompt,
                            ),
                        )
                    }
                    "paired" -> {
                        val token = json.optString("token")
                        val hostId = json.optString("host_id")
                        val serverFp = json.optString("cert_fingerprint")
                        val capturedFp = peerCertFingerprint
                        val fpMismatch = capturedFp.isNotBlank() && serverFp.isNotBlank() &&
                            !capturedFp.equals(serverFp, ignoreCase = true)
                        val url = currentUrl
                        if (token.isNotBlank() && hostId.isNotBlank() && url != null && !fpMismatch &&
                            (!url.startsWith("wss://") || capturedFp.isNotBlank())) {
                            val boundFp = capturedFp
                            pairingStore.save(url, PairedCredential(token = token, hostId = hostId, certFingerprint = boundFp))
                            expectedHostId = hostId
                            expectedFingerprint = boundFp
                            _events.tryEmit(VoiceBridgeEvent.PairingState(paired = true, code = ""))
                            _events.tryEmit(VoiceBridgeEvent.Status(ConnectionPhase.CONNECTING, "配对成功，正在连接会话…"))
                            retryVoice()
                        } else {
                            disconnectInternal(emitDisconnected = false)
                            _events.tryEmit(VoiceBridgeEvent.PairingState(paired = false, code = ""))
                            _events.tryEmit(
                                VoiceBridgeEvent.Status(
                                    ConnectionPhase.ERROR,
                                    if (fpMismatch) "证书指纹校验失败，已终止配对。" else "配对凭据无效，请重试。",
                                    stopRetry = true,
                                ),
                            )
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
                json.optString("action").takeIf { it in motionClips },
            ))

            "audio_turn" -> audioRouter.onTurnStart(socket, json.optLong("turn_id", 0L), System.nanoTime())

            "interrupt" -> {
                if (audioRouter.onInterrupt(socket, json.optLong("turn_id", 0L))) {
                    audioEngine.clearPlayback()
                }
            }
        }
    }

    companion object {
        private fun isLoopbackHost(host: String): Boolean {
            val bare = host.trim('[', ']').lowercase()
            return bare == "localhost" || bare == "127.0.0.1" || bare == "::1"
        }

        internal fun sha256Hex(bytes: ByteArray): String =
            MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

        private fun buildPinnedClient(
            base: OkHttpClient,
            expectedFingerprint: String,
            onPeerFingerprint: (String) -> Unit,
        ): OkHttpClient {
            val trustManager = object : X509TrustManager {
                override fun checkClientTrusted(chain: Array<out X509Certificate>, authType: String) = Unit
                override fun checkServerTrusted(chain: Array<out X509Certificate>, authType: String) {
                    if (chain.isEmpty()) throw CertificateException("Empty server certificate chain")
                    val fp = sha256Hex(chain[0].encoded)
                    if (expectedFingerprint.isNotBlank() && !fp.equals(expectedFingerprint, ignoreCase = true)) {
                        throw CertificateException("Host certificate fingerprint mismatch")
                    }
                    onPeerFingerprint(fp)
                }
                override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
            }
            val sslContext = SSLContext.getInstance("TLS").apply {
                init(null, arrayOf<TrustManager>(trustManager), SecureRandom())
            }
            return base.newBuilder()
                .sslSocketFactory(sslContext.socketFactory, trustManager)
                .hostnameVerifier { _, _ -> true }
                .build()
        }

        internal fun normalizeWebSocketUrl(raw: String): String? {
            val trimmed = raw.trim()
            if (trimmed.isEmpty()) return null
            val address = when {
                trimmed.startsWith("ws://") || trimmed.startsWith("wss://") -> trimmed
                "://" in trimmed -> return null
                else -> {
                    val hostOnly = trimmed.substringBefore('/').let { auth ->
                        if (auth.startsWith("[")) auth.substringBefore("]") + "]" else auth.substringBefore(":")
                    }
                    if (isLoopbackHost(hostOnly)) "ws://$trimmed" else "wss://$trimmed"
                }
            }
            val authority = address.substringAfter("://").substringBefore('/')
            if (authority.isBlank() || authority.endsWith(':') || address.any { it.isWhitespace() }) return null
            val parsed = address.replaceFirst("ws", "http").toHttpUrlOrNull() ?: return null
            if (address.startsWith("ws://") && !isLoopbackHost(parsed.host)) return null
            if (parsed.username.isNotEmpty() || parsed.password.isNotEmpty()) return null
            return address
        }
    }
}
