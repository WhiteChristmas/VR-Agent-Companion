package com.example.picospatialdemo.pa7f3c912.data.repository

import com.example.picospatialdemo.pa7f3c912.domain.model.VoiceBridgeEvent
import kotlinx.coroutines.flow.Flow

/** Contract for connecting to the PC Gemini Live bridge and streaming audio/text. */
interface VoiceAgentRepository {
    fun speechLevel(): Float = 0f
    val events: Flow<VoiceBridgeEvent>

    fun connect(serverAddress: String)

    fun isPaired(serverAddress: String): Boolean = false

    fun unpair(serverAddress: String) = Unit

    fun reportMotion(id: String, clips: Set<String>) = Unit
    fun changeRole(id: String) = Unit
    fun restOpportunity() = Unit
    fun retryVoice()

    fun disconnect()

    fun setMuted(muted: Boolean)

    /** True when queued locally. This does not confirm delivery to the PC. */
    fun sendText(text: String): Boolean
    fun clearConsoleHistory() = Unit

    fun requestConsole(id: String, mode: String, version: Long, cancel: Boolean): Boolean = false

    fun sendImage(question: String, jpeg: String): Boolean = false

    fun release()
}
