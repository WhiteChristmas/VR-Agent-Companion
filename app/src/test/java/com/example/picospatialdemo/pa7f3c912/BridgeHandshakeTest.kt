package com.example.picospatialdemo.pa7f3c912

import com.example.picospatialdemo.pa7f3c912.data.repository.BridgeVoiceRepository
import com.example.picospatialdemo.pa7f3c912.data.repository.ConnectionAudioRouter
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.domain.model.VoiceBridgeEvent
import java.net.InetAddress
import java.net.ServerSocket
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.async
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BridgeHandshakeTest {
    @Test
    fun silentPortTriggersRetryableFailure() = runBlocking {
        ServerSocket(0, 1, InetAddress.getByName("127.0.0.1")).use { server ->
            server.soTimeout = 4000
            val repository = BridgeVoiceRepository()
            try {
                val failure = async(start = CoroutineStart.UNDISPATCHED) {
                    repository.events.first {
                        it is VoiceBridgeEvent.Status && it.phase == ConnectionPhase.ERROR
                    } as VoiceBridgeEvent.Status
                }
                repository.connect("127.0.0.1:${server.localPort}")
                server.accept().use { peer ->
                    peer.soTimeout = 4000
                    assertTrue(peer.getInputStream().bufferedReader().readLine().startsWith("GET "))
                    // Keep TCP open without responding to the upgrade request.
                    val status = withTimeout(10000) { failure.await() }
                    assertTrue(status.detail.contains("超时"))
                }
            } finally {
                repository.release()
            }
        }
    }

    @Test
    fun reconnectAndHostSwitchIsolateAudioTurnsAndIgnoreLateOldSocketEvents() {
        val router = ConnectionAudioRouter<String>()

        // Connection 1 (manual disconnect): turn 4 interrupted -> stale frame dropped.
        router.activate("conn-1")
        assertTrue(router.onTurnStart("conn-1", 4L, 1_000_000L))
        assertTrue(router.onInterrupt("conn-1", 4L))
        assertEquals(-1L to -1L, router.onAudioChunk("conn-1", 1_500_000L))
        assertTrue(router.deactivate("conn-1"))

        // Connection 2 (reconnect to same host): turn 1 accepted with 1 ms delay and acked once.
        router.activate("conn-2")
        assertTrue(router.onTurnStart("conn-2", 1L, 2_000_000L))
        // Late interrupt, chunk, and close from conn-1 are ignored completely.
        assertFalse(router.onInterrupt("conn-1", 99L))
        assertEquals(-1L to -1L, router.onAudioChunk("conn-1", 2_500_000L))
        assertFalse(router.deactivate("conn-1"))
        assertTrue(router.isActive("conn-2"))
        // Fresh chunk on conn-2 acks once with delay 1 ms; subsequent chunk plays without re-acking.
        assertEquals(1L to 1L, router.onAudioChunk("conn-2", 3_000_000L))
        assertNull(router.onAudioChunk("conn-2", 3_500_000L))

        // Connection 3 (switch host without manual disconnect): old turn 4/interrupt cannot affect host B.
        router.activate("conn-3-hostB")
        assertFalse(router.onTurnStart("conn-2", 4L, 4_000_000L))
        assertFalse(router.onInterrupt("conn-2", 4L))
        assertFalse(router.deactivate("conn-2"))
        assertTrue(router.onTurnStart("conn-3-hostB", 1L, 5_000_000L))
        assertEquals(1L to 1L, router.onAudioChunk("conn-3-hostB", 6_000_000L))
        assertNull(router.onAudioChunk("conn-3-hostB", 6_500_000L))
    }
}
