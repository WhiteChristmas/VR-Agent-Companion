package com.example.picospatialdemo.pa7f3c912.domain.model

/** Connection lifecycle phase between the headset app and the PC Gemini Live bridge. */
enum class ConnectionPhase {
    DISCONNECTED,
    CONNECTING,
    PAIRING,
    VOICE_CONNECTING,
    VOICE_ERROR,
    CONNECTED,
    ERROR,
}

/** Speaker identity for entries in the live transcript feed. */
enum class SpeakerRole {
    USER,
    AGENT,
    SYSTEM,
}

/** A single transcript or status message displayed in the conversation feed. */
data class TranscriptMessage(
    val id: Long,
    val role: SpeakerRole,
    val text: String,
)

/** A PC-side tool invocation status event reported by the bridge. */
data class ToolActivity(
    val id: Long,
    val name: String,
    val status: String,
    val summary: String,
    val callId: String = "",
    val cli: Boolean = false,
    val expired: Boolean = false,
)

enum class PetMood {
    IDLE, LISTENING, RECOGNIZING, THINKING, WORKING, HAPPY, SPEAKING, ERROR;

    companion object {
        fun fromWire(value: String) = entries.firstOrNull { it.name.equals(value, ignoreCase = true) } ?: IDLE
    }
}

/** Events emitted by [com.example.picospatialdemo.pa7f3c912.data.repository.VoiceAgentRepository]. */
sealed interface VoiceBridgeEvent {
    data class ConsoleAccess(val requested: Set<String>, val available: Set<String>) : VoiceBridgeEvent
    data class Status(
        val phase: ConnectionPhase,
        val detail: String,
        val agentBusy: Boolean = false,
        val stopRetry: Boolean = false,
    ) : VoiceBridgeEvent

    data class PairingState(val paired: Boolean, val code: String = "") : VoiceBridgeEvent

    data class Pet(val mood: PetMood, val action: String? = null) : VoiceBridgeEvent

    data class AgentReady(val audioInput: Boolean, val visionModel: String = "") : VoiceBridgeEvent

    data class Transcript(val role: SpeakerRole, val text: String) : VoiceBridgeEvent

    data class ToolUpdate(
        val name: String,
        val status: String,
        val summary: String,
        val callId: String = "",
        val cli: Boolean = false,
    ) : VoiceBridgeEvent

    data class CliPage(val callId: String, val mode: String, val version: Long = -1, val text: String = "") : VoiceBridgeEvent
}
