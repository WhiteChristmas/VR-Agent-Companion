package com.example.picospatialdemo.pa7f3c912.ui.voice

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.picospatialdemo.pa7f3c912.data.repository.BridgeVoiceRepository
import com.example.picospatialdemo.pa7f3c912.data.repository.VoiceAgentRepository
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.domain.model.PetMood
import com.example.picospatialdemo.pa7f3c912.domain.model.SpeakerRole
import com.example.picospatialdemo.pa7f3c912.domain.model.ToolActivity
import com.example.picospatialdemo.pa7f3c912.domain.model.TranscriptMessage
import com.example.picospatialdemo.pa7f3c912.domain.model.VoiceBridgeEvent
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

private val initialRetrySeconds = listOf(1, 3, 6)
private val recoverySeconds = initialRetrySeconds + listOf(10, 15, 20, 30)

class VoiceViewModel(
    private val repository: VoiceAgentRepository,
    private val nowMs: () -> Long = { System.nanoTime() / 1_000_000L },
) : ViewModel() {

    private val _uiState = MutableStateFlow(
        VoiceUiState(isPaired = repository.isPaired(VoiceUiState.DEFAULT_BRIDGE_ADDRESS)),
    )
    val uiState: StateFlow<VoiceUiState> = _uiState.asStateFlow()

    fun reportModel(role: CompanionRole, outfit: Outfit, model: StageModel?) {
        _uiState.update { state ->
            if (state.role != role || state.outfit != outfit) state else state.copy(stageModel = model)
        }
    }

    fun reportMotion(roleId: String, clips: Set<String>) {
        if (_uiState.value.role.id != roleId) return
        repository.reportMotion(roleId, clips)
        _uiState.update { it.copy(action = it.action?.takeIf(clips::contains)) }
    }

    private var nextMessageId = 1L

    private var connectionRequested = false
    private var noticeExpiry: Job? = null
    private var reconnect: Job? = null
    private var attempts = 0
    private var established = false

    init {
        viewModelScope.launch {
            repository.events.collect { event ->
                handleBridgeEvent(event)
            }
        }
    }

    fun vowel() = repository.vowel()
    fun speechLevel() = repository.speechLevel()

    private var feelingExpiry: Job? = null

    private fun feel(feeling: Feeling) {
        feelingExpiry?.cancel()
        _uiState.update { it.copy(feeling = feeling, reactionId = it.reactionId + 1) }
        if (feeling != Feeling.CALM) {
            feelingExpiry = viewModelScope.launch {
                delay(60_000)
                _uiState.update { it.copy(feeling = Feeling.CALM) }
            }
        }
    }

    private var performance: Job? = null
    private var step = 0L
    private var tapIndex = 0

    private fun stopMoves() {
        performance?.cancel()
        performance = null
        _uiState.update { it.copy(preview = null) }
    }

    private fun playMoves(event: Event.PlayMoves, isBreak: Boolean = false, tapLine: String? = null) {
        if (!_uiState.value.canPreview || event.moves.isEmpty()) return
        val moves = event.moves.take(PetMove.LIMIT)
        stopMoves()
        performance = viewModelScope.launch {
            var deadline = nowMs()
            do {
                moves.forEachIndexed { index, move ->
                    val preview = Preview(move, index + 1, moves.size, ++step, isBreak, tapLine)
                    _uiState.update { it.copy(preview = preview) }
                    // Compensate small scheduler delays. After suspension, resume
                    // at normal speed instead of racing through missed gestures.
                    deadline = maxOf(deadline, nowMs() - 150) + move.ms
                    delay(deadline - nowMs())
                }
            } while (event.loop)
            _uiState.update { it.copy(preview = null) }
        }
    }

    fun sendImage(question: String, jpeg: String, expectedModel: String, expectedAddress: String): Boolean {
        val state = _uiState.value
        if (state.phase != ConnectionPhase.CONNECTED || state.visionModel.isBlank() ||
            state.visionModel != expectedModel || state.serverAddress != expectedAddress ||
            question.isBlank() || question.length > 500 || jpeg.length !in 1..1_400_000) return false
        if (!repository.sendImage(question, jpeg)) return false
        stopMoves()
        return true
    }

    fun onEvent(event: Event) {
        if (event == Event.StartListeningClicked || event == Event.DisconnectClicked ||
            event == Event.SendTextClicked || event == Event.PlaySignature) stopMoves()
        when (event) {
            is Event.ViewpointChanged -> _uiState.update { it.copy(viewpoint = event.label) }
            is Event.ChangeRole -> {
                if (_uiState.value.role == event.role) return
                tapIndex = 0
                stopMoves()
                feelingExpiry?.cancel()
                repository.changeRole(event.role.id)
                _uiState.update {
                    it.copy(role = event.role, stageModel = null, action = null, feeling = Feeling.CALM,
                        idleStyle = if (event.role == CompanionRole.WHALE) IdleStyle.PLAYFUL else IdleStyle.NORMAL)
                }
            }
            is Event.ChangeOutfit -> _uiState.update {
                if (it.outfit == event.outfit) it else it.copy(outfit = event.outfit, stageModel = null)
            }
            is Event.BreakReminders -> {
                if (!event.enabled && _uiState.value.preview?.isBreak == true) stopMoves()
                _uiState.update { it.copy(breakReminders = event.enabled) }
            }
            is Event.FollowUserGaze -> _uiState.update { it.copy(followUserGaze = event.enabled) }
            is Event.ChangeCharacterHeight -> _uiState.update { it.copy(characterHeightM = clampCharacterHeight(event.meters)) }
            Event.RestOpportunity -> {
                val state = _uiState.value
                if (state.localAgent && state.phase == ConnectionPhase.CONNECTED && !state.isMuted &&
                    !state.breakReminders && state.canPreview && state.preview == null && state.draftText.isBlank() &&
                    state.toolActivities.none { it.status == "running" || it.status == "awaiting_approval" }
                ) repository.restOpportunity()
            }
            Event.BreakDue -> {
                val state = _uiState.value
                if (state.breakReminders && state.canPreview && state.preview == null &&
                    state.toolActivities.none { it.status == "running" }) {
                    playMoves(Event.PlayMoves(listOf(PetMove.stretch, PetMove.wave)), isBreak = true)
                }
            }
            is Event.ChangeIdleStyle -> _uiState.update { it.copy(idleStyle = event.style) }
            is Event.PlayMoves -> playMoves(event)
            is Event.OfflineTap -> {
                val state = _uiState.value
                if (state.role != event.role || state.voiceActive || !state.canPreview || state.preview != null) return
                val responses = event.role.tapResponses()
                val (line, move) = responses.getOrNull(tapIndex) ?: return
                tapIndex = (tapIndex + 1) % responses.size
                playMoves(Event.PlayMoves(listOf(move)), tapLine = line)
            }
            Event.StopMoves -> stopMoves()
            is Event.ServerAddressChanged -> {
                _uiState.update {
                    it.copy(
                        serverAddress = event.value,
                        isPaired = repository.isPaired(event.value),
                        pairingCode = "",
                    )
                }
            }

            Event.UnpairClicked -> {
                val address = _uiState.value.serverAddress
                repository.unpair(address)
                _uiState.update { it.copy(isPaired = false, pairingCode = "") }
            }

            is Event.MicPermissionUpdated -> {
                val mute = !event.granted && connectionRequested
                if (mute) repository.setMuted(true)
                _uiState.update {
                    it.copy(hasMicPermission = event.granted, isMuted = it.isMuted || mute)
                }
            }

            Event.ConnectClicked -> connectWithMicCheck(unmute = false)

            Event.StartListeningClicked -> {
                val state = _uiState.value
                if (!state.hasMicPermission || !state.audioInput) return
                when (state.phase) {
                    ConnectionPhase.DISCONNECTED, ConnectionPhase.ERROR -> connectWithMicCheck(unmute = true)
                    ConnectionPhase.VOICE_ERROR -> {
                        _uiState.update {
                            it.copy(
                                phase = ConnectionPhase.VOICE_CONNECTING,
                                statusDetail = "正在重连语音服务",
                                isMuted = false,
                            )
                        }
                        repository.setMuted(false)
                        repository.retryVoice()
                    }
                    ConnectionPhase.CONNECTED -> {
                        val nextMuted = !state.isMuted
                        _uiState.update { it.copy(isMuted = nextMuted) }
                        repository.setMuted(nextMuted)
                    }
                    ConnectionPhase.CONNECTING, ConnectionPhase.PAIRING, ConnectionPhase.VOICE_CONNECTING -> {
                        connectionRequested = false
                        reconnect?.cancel()
                        repository.disconnect()
                    }
                }
            }

            Event.RetryVoiceClicked -> {
                if (_uiState.value.phase == ConnectionPhase.VOICE_ERROR) {
                    _uiState.update { it.copy(phase = ConnectionPhase.VOICE_CONNECTING, statusDetail = "正在重连语音服务") }
                    repository.retryVoice()
                }
            }

            Event.DisconnectClicked -> {
                connectionRequested = false
                reconnect?.cancel()
                repository.disconnect()
            }

            Event.ToggleMuteClicked -> {
                val state = _uiState.value
                if (state.isMuted && (!state.hasMicPermission || !state.audioInput)) return
                if (state.preview?.tapLine != null) stopMoves()
                val nextMuted = !state.isMuted
                _uiState.update { it.copy(isMuted = nextMuted) }
                repository.setMuted(nextMuted)
            }

            is Event.PanelVisibilityChanged -> {
                _uiState.update { it.copy(isPanelOpen = event.open) }
            }

            is Event.DraftTextChanged -> {
                _uiState.update { it.copy(draftText = event.value, draftSendFailed = false) }
            }

            Event.PlaySignature -> {
                val state = _uiState.value
                if (state.phase == ConnectionPhase.CONNECTED && state.mood == PetMood.IDLE) {
                    repository.sendText("说口头禅")
                }
            }

            Event.SendTextClicked -> {
                val text = _uiState.value.draftText.trim()
                if (text.isNotEmpty() && _uiState.value.phase == ConnectionPhase.CONNECTED) {
                    val queued = repository.sendText(text)
                    _uiState.update {
                        if (queued) it.copy(draftText = "", draftSendFailed = false)
                        else it.copy(draftSendFailed = true)
                    }
                }
            }

            Event.CloseConsole -> _uiState.update { it.copy(console = null) }
            is Event.ReadConsole -> {
                val state = _uiState.value
                val task = state.toolActivities.find { it.callId == event.id && it.cli && it.name == "run_codex_task" }
                if (state.phase != ConnectionPhase.CONNECTED || task == null ||
                    (event.cancel && task.status !in setOf("running", "awaiting_approval"))) return
                val page = state.console?.takeIf { it.callId == event.id && it.mode == event.mode }
                    ?: VoiceBridgeEvent.CliPage(event.id, event.mode)
                _uiState.update { it.copy(console = page) }
                if (!repository.requestConsole(event.id, event.mode, page.version, event.cancel)) {
                    _uiState.update { it.copy(console = page.copy(version = -2, text = "请求失败，请检查电脑连接。")) }
                }
            }
            Event.ClearFeedClicked -> {
                repository.clearConsoleHistory()
                feel(Feeling.CALM)
                _uiState.update {
                    it.copy(transcripts = emptyList(), toolActivities = emptyList(), taskNotice = "", noticeConsoleId = null,
                        liveSubtitle = "", console = null)
                }
            }
        }
    }

    private fun connectWithMicCheck(unmute: Boolean) {
        val state = _uiState.value
        reconnect?.cancel()
        connectionRequested = true
        attempts = 0
        established = false
        if (!state.hasMicPermission) {
            _uiState.update { it.copy(isMuted = true) }
            repository.setMuted(true)
        } else if (unmute && state.isMuted) {
            _uiState.update { it.copy(isMuted = false) }
            repository.setMuted(false)
        }
        repository.connect(state.serverAddress)
    }

    private fun handleBridgeEvent(event: VoiceBridgeEvent) {
        when (event) {
            is VoiceBridgeEvent.PairingState -> {
                _uiState.update { it.copy(isPaired = event.paired, pairingCode = event.code) }
            }

            is VoiceBridgeEvent.Status -> {
                if (event.agentBusy || _uiState.value.preview?.tapLine != null) stopMoves()
                if (event.stopRetry) connectionRequested = false
                val lost = event.phase == ConnectionPhase.DISCONNECTED || event.phase == ConnectionPhase.ERROR
                val delays = if (established) recoverySeconds else initialRetrySeconds
                val retry = lost && connectionRequested && attempts < delays.size
                if (lost) {
                    reconnect?.cancel()
                    feel(Feeling.CALM)
                }
                if (event.phase == ConnectionPhase.CONNECTED || event.phase == ConnectionPhase.VOICE_ERROR) {
                    established = true
                    attempts = 0
                    reconnect?.cancel()
                }
                val waitSeconds = if (retry) delays[attempts++] else 0
                if (retry) {
                    val address = _uiState.value.serverAddress
                    reconnect = viewModelScope.launch {
                        for (remaining in waitSeconds - 1 downTo 0) {
                            delay(1000L)
                            _uiState.update { it.copy(retrySeconds = remaining) }
                        }
                        if (connectionRequested) repository.connect(address)
                    }
                }
                _uiState.update {
                    it.copy(
                        phase = if (retry) ConnectionPhase.CONNECTING else event.phase,
                        pairingCode = if (event.phase == ConnectionPhase.PAIRING) it.pairingCode else "",
                        retrySeconds = waitSeconds,
                        statusDetail = if (retry) "正在重连电脑（$attempts/${delays.size}）" else event.detail.ifBlank { it.statusDetail },
                        visionModel = if (lost) "" else it.visionModel,
                        console = if (lost) null else it.console,
                        noticeConsoleId = if (lost) null else it.noticeConsoleId,
                        localAgent = !lost && it.localAgent,
                        audioInput = lost || it.audioInput,
                        mood = if (event.agentBusy) PetMood.THINKING else PetMood.IDLE,
                        action = null,
                        agentBusy = event.agentBusy,
                        taskNotice = if (event.phase == ConnectionPhase.DISCONNECTED ||
                            event.phase == ConnectionPhase.ERROR) "" else it.taskNotice,
                        toolActivities = if (event.phase == ConnectionPhase.DISCONNECTED ||
                            event.phase == ConnectionPhase.ERROR
                        ) {
                            it.toolActivities.map { tool ->
                                tool.copy(
                                    cli = false,
                                    status = if (tool.status in setOf("running", "awaiting_approval")) "unknown" else tool.status,
                                )
                            }
                        } else it.toolActivities,
                    )
                }
            }

            is VoiceBridgeEvent.AgentReady -> {
                if (event.audioInput && _uiState.value.preview?.tapLine != null) stopMoves()
                _uiState.update { it.copy(localAgent = true, audioInput = event.audioInput, visionModel = event.visionModel) }
            }

            is VoiceBridgeEvent.Pet -> {
                if (event.mood != PetMood.IDLE || event.action != null) stopMoves()
                val busy = event.mood in setOf(PetMood.RECOGNIZING, PetMood.THINKING, PetMood.WORKING)
                _uiState.update {
                    it.copy(mood = event.mood, action = event.action, agentBusy = busy,
                        actionSerial = if (event.action == null) it.actionSerial else it.actionSerial + 1)
                }
            }

            is VoiceBridgeEvent.Transcript -> {
                stopMoves()
                _uiState.update { state ->
                    val current = state.transcripts
                    val last = current.lastOrNull()
                    val updated = if (
                        last != null &&
                        last.role == event.role &&
                        event.role != SpeakerRole.SYSTEM
                    ) {
                        current.dropLast(1) + last.copy(text = mergeTranscriptChunk(last.text, event.text))
                    } else {
                        (current + TranscriptMessage(nextId(), event.role, event.text)).takeLast(60)
                    }
                    val nextSubtitle = when (event.role) {
                        SpeakerRole.AGENT -> updated.last().text
                        SpeakerRole.USER -> ""
                        SpeakerRole.SYSTEM -> state.liveSubtitle
                    }
                    state.copy(transcripts = updated, liveSubtitle = nextSubtitle)
                }
                if (event.role == SpeakerRole.USER) {
                    val line = _uiState.value.transcripts.last().text
                    feel(Feeling.fromSpeech(line))
                }
            }

            is VoiceBridgeEvent.ConsoleAccess -> _uiState.update { state ->
                state.copy(toolActivities = state.toolActivities.map { task ->
                    if (task.callId in event.requested && task.name == "run_codex_task" &&
                        task.status in setOf("done", "error", "cancelled")) {
                        val accessible = task.callId in event.available
                        task.copy(cli = accessible, expired = !accessible)
                    } else task
                })
            }
            is VoiceBridgeEvent.CliPage -> _uiState.update { state ->
                val page = state.console
                if (page?.callId == event.callId && page.mode == event.mode &&
                    (event.version == -2L || event.version >= page.version)) state.copy(console = event) else state
            }
            is VoiceBridgeEvent.ToolUpdate -> {
                if (event.name == "run_codex_task") {
                    val duplicate = event.callId.isNotBlank() && _uiState.value.toolActivities.any {
                        it.callId == event.callId && it.status == event.status
                    }
                    if (!duplicate) when (event.status) {
                        "done" -> feel(Feeling.RELIEVED)
                        "error" -> feel(Feeling.PUZZLED)
                    }
                }
                _uiState.update { state ->
                    val existingIndex = if (event.callId.isNotBlank()) {
                        state.toolActivities.indexOfLast { it.callId == event.callId }
                    } else {
                        -1
                    }
                    val updated = if (existingIndex >= 0) {
                        state.toolActivities.toMutableList().apply {
                            val current = this[existingIndex]
                            this[existingIndex] = current.copy(
                                name = event.name,
                                status = event.status,
                                summary = event.summary,
                                cli = event.cli,
                            )
                        }
                    } else {
                        val entry = ToolActivity(
                            id = nextId(),
                            name = event.name,
                            status = event.status,
                            summary = event.summary,
                            callId = event.callId,
                            cli = event.cli,
                        )
                        state.toolActivities.toMutableList().apply {
                            add(entry)
                            if (size > 30) {
                                val inactive = indexOfFirst { it.status !in setOf("running", "awaiting_approval") }
                                removeAt(inactive.coerceAtLeast(0))
                            }
                        }
                    }
                    val label = if (event.name == "run_codex_task") "Codex" else "电脑任务"
                    val elapsed = Regex("""^\[\d+(?:\.\d+)?s]""").find(event.summary)?.value.orEmpty()
                    val step = when {
                        event.status == "awaiting_approval" || event.summary.contains("等待电脑确认") ->
                            "等待电脑确认，请打开 Windows 客户端"
                        event.summary == "正在准备…" -> "正在准备"
                        event.name == "run_codex_task" -> codexStep(event.summary)
                        else -> null
                    }
                    val notice = when (event.status) {
                        "awaiting_approval" -> "$label 等待电脑确认，请打开 Windows 客户端"
                        "running" -> "$label ${step ?: "正在执行"} $elapsed".trim()
                        "done" -> "$label 已完成 $elapsed".trim()
                        "cancelled" -> "$label 已停止 $elapsed".trim()
                        "error" -> "$label 执行失败，请查看任务详情"
                        "unknown" -> "$label 结果未知，请核对电脑，切勿盲目重试"
                        else -> ""
                    }
                    state.copy(toolActivities = updated, taskNotice = notice,
                        noticeConsoleId = event.callId.takeIf { event.cli && it.isNotBlank() && event.name == "run_codex_task" })
                }
                noticeExpiry?.cancel()
                if (event.status !in setOf("running", "awaiting_approval")) noticeExpiry = viewModelScope.launch {
                    delay(10_000)
                    _uiState.update { state ->
                        val count = state.toolActivities.count { it.status in setOf("running", "awaiting_approval") }
                        state.copy(taskNotice = if (count > 0) "还有 $count 个任务正在执行" else "", noticeConsoleId = null)
                    }
                }
            }
        }
    }

    private fun mergeTranscriptChunk(existing: String, delta: String): String {
        if (existing.isEmpty()) return delta
        if (delta.isEmpty()) return existing
        val needsSpace = existing.last().isLetterOrDigit() && delta.first().isLetterOrDigit() &&
            existing.last().code < 128 && delta.first().code < 128
        return if (needsSpace) "$existing $delta" else "$existing$delta"
    }

    private fun nextId(): Long = nextMessageId++

    override fun onCleared() {
        feelingExpiry?.cancel()
        stopMoves()
        reconnect?.cancel()
        repository.release()
        super.onCleared()
    }

    companion object {
        fun factory(): ViewModelProvider.Factory = object : ViewModelProvider.Factory {
            @Suppress("UNCHECKED_CAST")
            override fun <T : ViewModel> create(modelClass: Class<T>): T {
                return VoiceViewModel(BridgeVoiceRepository()) as T
            }
        }
    }
}
