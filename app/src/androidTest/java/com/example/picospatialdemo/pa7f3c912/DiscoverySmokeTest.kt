package com.example.picospatialdemo.pa7f3c912

import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import androidx.test.platform.app.InstrumentationRegistry
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.browseComputers
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Test

class DiscoverySmokeTest {
    @Test fun discoverLocalAdvertisement() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val ctx = instrumentation.targetContext
        val manager = checkNotNull(ctx.getSystemService(NsdManager::class.java))
        val error = AtomicReference<String>()
        val found = ConcurrentHashMap<String, String>()
        val registration = object : NsdManager.RegistrationListener {
            override fun onRegistrationFailed(info: NsdServiceInfo, code: Int) { error.set("register $code") }
            override fun onServiceRegistered(info: NsdServiceInfo) = Unit
            override fun onServiceUnregistered(info: NsdServiceInfo) = Unit
            override fun onUnregistrationFailed(info: NsdServiceInfo, code: Int) = Unit
        }
        val service = NsdServiceInfo().apply {
            serviceName = "VR Agent fixture"
            serviceType = "_vrcompanion._tcp"
            port = 18767
        }
        lateinit var stop: () -> Unit
        instrumentation.runOnMainSync { stop = browseComputers(ctx, found, error::set) }
        try {
            manager.registerService(service, NsdManager.PROTOCOL_DNS_SD, registration)
            runBlocking {
                withTimeout(15000) {
                    while (found.values.none { it.endsWith(":18767") }) {
                        check(error.get() == null) { error.get() }
                        delay(100)
                    }
                }
            }
        } finally {
            instrumentation.runOnMainSync { stop() }
            manager.unregisterService(registration)
        }
    }
}
