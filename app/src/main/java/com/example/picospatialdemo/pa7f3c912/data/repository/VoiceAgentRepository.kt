package com.example.picospatialdemo.pa7f3c912.data.repository

import com.example.picospatialdemo.pa7f3c912.domain.model.VoiceBridgeEvent
import kotlinx.coroutines.flow.Flow

/** Contract for connecting to the PC Gemini Live bridge and streaming audio/text. */
interface VoiceAgentRepository {
    fun speechLevel(): Float = 0f
    val events: Flow<VoiceBridgeEvent>

    fun connect(serverAddress: String)

    fun retryVoice()

    fun disconnect()

    fun setMuted(muted: Boolean)

    fun sendText(text: String)
    fun clearConsoleHistory() = Unit

    fun requestConsole(id: String, mode: String, version: Long, cancel: Boolean): Boolean = false

    fun sendImage(question: String, jpeg: String): Boolean = false

    fun release()
}
