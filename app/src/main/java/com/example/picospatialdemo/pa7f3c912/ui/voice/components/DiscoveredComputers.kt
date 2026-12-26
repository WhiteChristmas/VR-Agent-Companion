package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import android.net.Network
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.pico.spatial.ui.design.Button
import com.pico.spatial.ui.design.ButtonDefaults
import com.pico.spatial.ui.design.PicoTheme
import com.pico.spatial.ui.design.Text
import java.net.Inet4Address

internal fun discoveredAddress(host: java.net.InetAddress, port: Int, tls: Boolean = false): String? {
    if (host is Inet4Address && host.isSiteLocalAddress && port in 1..65535) {
        return if (tls) "wss://${host.hostAddress}:$port" else "${host.hostAddress}:$port"
    }
    return null
}

/** Browse only during address editing. A discovery result never opens a socket on its own. */
@Composable
internal fun DiscoveredComputers(select: (String) -> Unit) {
    val context = LocalContext.current
    val addresses = remember { mutableStateMapOf<String, String>() }
    var message by remember { mutableStateOf("正在查找局域网电脑，也可手动输入地址") }
    DisposableEffect(context) {
        val stop = browseComputers(context, addresses) { message = it }
        onDispose { stop() }
    }
    Text(if (addresses.isEmpty()) message else "选择电脑，请核对桌面端显示的地址", style = PicoTheme.typography.labelMedium)
    if (addresses.isNotEmpty()) LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(addresses.values.distinct().sorted()) { address ->
            Button(onClick = { select(address) }, size = ButtonDefaults.Small) { Text(address) }
        }
    }
}

internal fun browseComputers(
    context: android.content.Context,
    addresses: MutableMap<String, String>,
    failure: (String) -> Unit,
): () -> Unit {
    val manager = context.getSystemService(NsdManager::class.java)
    val callbacks = mutableMapOf<String, NsdManager.ServiceInfoCallback>()
    var active = true
    val listener = object : NsdManager.DiscoveryListener {
        override fun onDiscoveryStarted(type: String) = Unit
        override fun onDiscoveryStopped(type: String) = Unit
        override fun onStopDiscoveryFailed(type: String, code: Int) = Unit
        override fun onStartDiscoveryFailed(type: String, code: Int) {
            failure("无法搜索，请手动输入电脑地址")
        }

        override fun onServiceFound(info: NsdServiceInfo) {
            val name = info.serviceName
            if (!active || name in callbacks || callbacks.size >= 12) return
            val callback = object : NsdManager.ServiceInfoCallback {
                override fun onServiceUpdated(service: NsdServiceInfo) {
                    if (!active || callbacks[name] !== this) return
                    val tls = service.attributes["tls"]?.decodeToString() == "1"
                    val address = service.hostAddresses.firstNotNullOfOrNull { discoveredAddress(it, service.port, tls) }
                    if (address != null) addresses[name] = address else addresses.remove(name)
                }
                override fun onServiceLost() {
                    if (callbacks[name] === this) addresses.remove(name)
                }
                override fun onServiceInfoCallbackRegistrationFailed(code: Int) {
                    callbacks.remove(name, this)
                }
                override fun onServiceInfoCallbackUnregistered() = Unit
            }
            callbacks[name] = callback
            runCatching { manager?.registerServiceInfoCallback(info, context.mainExecutor, callback) }
                .onFailure { callbacks.remove(name) }
        }

        override fun onServiceLost(info: NsdServiceInfo) {
            addresses.remove(info.serviceName)
            callbacks.remove(info.serviceName)?.let { runCatching { manager?.unregisterServiceInfoCallback(it) } }
        }
    }
    runCatching {
        checkNotNull(manager).discoverServices("_vrcompanion._tcp", NsdManager.PROTOCOL_DNS_SD,
            null as Network?, context.mainExecutor, listener)
    }.onFailure { failure("无法搜索，请手动输入电脑地址") }
    return {
        active = false
        runCatching { manager?.stopServiceDiscovery(listener) }
        callbacks.values.toList().forEach { runCatching { manager?.unregisterServiceInfoCallback(it) } }
        callbacks.clear()
    }
}
