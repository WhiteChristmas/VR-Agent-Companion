package com.example.picospatialdemo.pa7f3c912.ui.voice

import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.domain.model.PetMood
import com.example.picospatialdemo.pa7f3c912.domain.model.ToolActivity
import com.example.picospatialdemo.pa7f3c912.domain.model.TranscriptMessage
import com.example.picospatialdemo.pa7f3c912.domain.model.VoiceBridgeEvent

enum class Headwear(val title: String, val frame: Int) {
    NONE("原装", 0), CAP("绒帽", 1), PHONES("耳机", 2)
}

enum class CompanionRole(val id: String, val title: String) {
    NAIWA("naiwa", "奶蛙"), WHALE("whale", "DeepSeek 大肥鱼"), DRAGON("dragon", "GPT 龙娘")
}

data class Outfit(val headwear: Headwear = Headwear.NONE, val studio: Boolean = false) {
    val frame: Float get() = headwear.frame + if (studio) 3f else 0f
}

data class VoiceUiState(
    val outfit: Outfit = Outfit(),
    val visionModel: String = "",
    val viewpoint: String = "正面",
    val role: CompanionRole = CompanionRole.NAIWA,
    val stageModel: StageModel? = null,
    val serverAddress: String = DEFAULT_BRIDGE_ADDRESS,
    val isPaired: Boolean = false,
    val pairingCode: String = "",
    val phase: ConnectionPhase = ConnectionPhase.DISCONNECTED,
    val statusDetail: String = "Ready to connect",
    val retrySeconds: Int = 0,
    val localAgent: Boolean = false,
    val audioInput: Boolean = true,
    val mood: PetMood = PetMood.IDLE,
    val feeling: Feeling = Feeling.CALM,
    val reactionId: Long = 0,
    val breakReminders: Boolean = false,
    val followUserGaze: Boolean = true,
    val characterHeightM: Float = DEFAULT_CHARACTER_HEIGHT_M,
    val idleStyle: IdleStyle = IdleStyle.NORMAL,
    val actionSerial: Long = 0,
    val preview: Preview? = null,
    val action: String? = null,
    val agentBusy: Boolean = false,
    val isMuted: Boolean = false,
    val hasMicPermission: Boolean = false,
    val draftText: String = "",
    val draftSendFailed: Boolean = false,
    val liveSubtitle: String = "",
    val isPanelOpen: Boolean = false,
    val transcripts: List<TranscriptMessage> = emptyList(),
    val taskNotice: String = "",
    val noticeConsoleId: String? = null,
    val console: VoiceBridgeEvent.CliPage? = null,
    val toolActivities: List<ToolActivity> = emptyList(),
) {
    val characterName get() = role.title
    val canPreview: Boolean get() = mood == PetMood.IDLE && !agentBusy
    val voiceActive: Boolean get() = phase == ConnectionPhase.CONNECTED && audioInput && !isMuted

    fun consoleTask(selected: String): ToolActivity? {
        val jobs = toolActivities.filter { it.name == "run_codex_task" }
        return jobs.find { selected.isNotBlank() && it.callId == selected }
            ?: jobs.lastOrNull { it.status == "running" } ?: jobs.lastOrNull()
    }

    val pcConnected: Boolean
        get() = phase == ConnectionPhase.CONNECTED || phase == ConnectionPhase.VOICE_CONNECTING ||
            phase == ConnectionPhase.VOICE_ERROR

    companion object {
        const val DEFAULT_CHARACTER = "奶蛙"
        const val DEFAULT_BRIDGE_ADDRESS = "192.168.31.113:8765"
    }
}

sealed interface Event {
    data class ReadConsole(val id: String, val mode: String, val cancel: Boolean = false) : Event
    data object CloseConsole : Event
    data class ServerAddressChanged(val value: String) : Event

    data object UnpairClicked : Event

    data class MicPermissionUpdated(val granted: Boolean) : Event

    data object ConnectClicked : Event

    data object StartListeningClicked : Event

    data object RetryVoiceClicked : Event

    data object DisconnectClicked : Event

    data object ToggleMuteClicked : Event

    data class PanelVisibilityChanged(val open: Boolean) : Event

    data class DraftTextChanged(val value: String) : Event

    data object SendTextClicked : Event
    data class ViewpointChanged(val label: String) : Event
    data class ChangeRole(val role: CompanionRole) : Event
    data class ChangeOutfit(val outfit: Outfit) : Event
    data class BreakReminders(val enabled: Boolean) : Event
    data class FollowUserGaze(val enabled: Boolean) : Event
    data class ChangeCharacterHeight(val meters: Float) : Event
    data object BreakDue : Event
    data object RestOpportunity : Event
    data class ChangeIdleStyle(val style: IdleStyle) : Event
    data class PlayMoves(val moves: List<PetMove>, val loop: Boolean = false) : Event
    data class OfflineTap(val role: CompanionRole) : Event
    data object StopMoves : Event
    data object PlaySignature : Event

    data object ClearFeedClicked : Event
}
