package com.example.picospatialdemo.pa7f3c912

import com.example.picospatialdemo.pa7f3c912.data.repository.BridgeVoiceRepository
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.domain.model.VoiceBridgeEvent
import java.net.InetAddress
import java.net.ServerSocket
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.async
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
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
}
