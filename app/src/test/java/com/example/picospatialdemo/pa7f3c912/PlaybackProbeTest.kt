package com.example.picospatialdemo.pa7f3c912

import com.example.picospatialdemo.pa7f3c912.data.repository.ConnectionAudioRouter
import com.example.picospatialdemo.pa7f3c912.platform.PlaybackProbe
import com.example.picospatialdemo.pa7f3c912.platform.PlaybackStart
import org.junit.Assert.*
import org.junit.Test

class PlaybackProbeTest {
    private val probe = PlaybackProbe()
    private val results = mutableListOf<PlaybackStart>()
    private val pcm = byteArrayOf(-76, 0, 75, -1) // +180, -181

    @Test fun waitsForVoiceAfterPrimerAndPartialWrites() {
        assertFalse(probe.written(ByteArray(4), 0, 4, 0))
        probe.begin(1_000_000) { results.add(it) }
        assertFalse(probe.written(ByteArray(6), 0, 6, 2_000_000))
        assertFalse(probe.written(pcm, 0, 2, 3_000_000))
        assertTrue(probe.written(pcm, 2, 2, 4_000_000))
        assertTrue(probe.poll(6, 5_000_000))
        assertTrue(results.isEmpty())
        assertFalse(probe.poll(7, 9_000_000))
        assertFalse(probe.written(pcm, 0, 4, 10_000_000))
        assertFalse(probe.poll(9, 11_000_000))
        assertEquals(listOf(PlaybackStart(3, 8)), results)
    }

    @Test fun wrapAtUnsigned32BitBoundary() {
        val wrapped = PlaybackProbe(0xfffffffeL)
        wrapped.begin(0) { results.add(it) }
        assertTrue(wrapped.written(pcm, 0, 4, 1))
        assertTrue(wrapped.poll(-1, 2))
        assertFalse(wrapped.poll(0, 3))
        assertEquals(1, results.size)
    }

    @Test fun resetTimeoutAndReplacementDiscardPendingCallbacks() {
        repeat(3) { step ->
            probe.begin(0) { fail("stale callback") }
            assertTrue(probe.written(pcm, 0, 4, 1))
            when (step) {
                0 -> probe.reset()
                1 -> assertFalse(probe.poll(0, 30_000_000_001L))
                2 -> probe.begin(2) { fail("silent turn") }
            }
            assertFalse(probe.poll(8, 10))
        }
    }

    @Test fun duplicateMarkersAndStaleInterruptsDoNotRearmOrFlush() {
        val router = ConnectionAudioRouter<Any>()
        val socket = Any()
        router.activate(socket)
        router.onTurnStart(socket, 2, 0)
        assertEquals(2L to 1L, router.onAudioChunk(socket, 1_000_000))
        router.onTurnStart(socket, 2, 2_000_000)
        assertNull(router.onAudioChunk(socket, 3_000_000))
        assertFalse(router.onInterrupt(socket, 1))
        assertTrue(router.isCurrent(socket, 2))
        router.onInterrupt(socket, 2)
        assertFalse(router.isCurrent(socket, 2))
        router.onTurnStart(socket, 3, 4_000_000)
        val next = Any()
        router.activate(next)
        router.onTurnStart(next, 3, 0)
        assertFalse(router.isCurrent(socket, 3))
        assertTrue(router.isCurrent(next, 3))
    }
}
