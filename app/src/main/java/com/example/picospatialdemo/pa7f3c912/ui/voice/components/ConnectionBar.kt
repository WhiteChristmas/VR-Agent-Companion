package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.example.picospatialdemo.pa7f3c912.data.repository.BridgeVoiceRepository
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.Event
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceUiState
import com.pico.spatial.ui.design.*
import com.pico.spatial.ui.design.windows.AlertDialog

@Composable
fun ConnectionBar(
    state: VoiceUiState,
    onEvent: (Event) -> Unit,
    onRequestMicPermission: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val connected = state.phase == ConnectionPhase.CONNECTED
    val connecting = state.phase == ConnectionPhase.CONNECTING ||
        state.phase == ConnectionPhase.PAIRING || state.phase == ConnectionPhase.VOICE_CONNECTING
    val retryVoice = state.phase == ConnectionPhase.VOICE_ERROR
    Row(
        modifier = modifier,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (retryVoice) {
            Button(onClick = { onEvent(Event.RetryVoiceClicked) }, size = ButtonDefaults.Small) {
                Text("重试语音")
            }
        } else if (connected && state.audioInput && !state.hasMicPermission) {
            Button(onClick = onRequestMicPermission, size = ButtonDefaults.Small) {
                Text("启用语音")
            }
        } else if (connected && state.audioInput) {
            ToggleButton(
                checked = state.isMuted,
                onCheckedChange = { onEvent(Event.ToggleMuteClicked) },
                size = ToggleButtonDefaults.Small,
            ) {
                VoiceIcon(if (state.isMuted) Glyph.Muted else Glyph.Mic, size = 18.dp)
                Spacer(Modifier.width(6.dp))
                Text(if (state.isMuted) "取消静音" else "静音")
            }
        }
        Button(
            size = ButtonDefaults.Small,
            onClick = {
                when {
                    connected || connecting || retryVoice -> onEvent(Event.DisconnectClicked)
                    else -> onEvent(Event.ConnectClicked)
                }
            },
            leadingIcon = if (connected || retryVoice) null else {
                { VoiceIcon(Glyph.Monitor, size = 18.dp) }
            },
        ) {
            Text(when {
                connected || retryVoice -> "断开"
                state.phase == ConnectionPhase.PAIRING -> "取消配对"
                connecting -> "取消连接"
                state.phase == ConnectionPhase.ERROR -> "重新连接"
                else -> "连接电脑"
            })
        }
    }
}

@Composable
fun WorkspaceBar(state: VoiceUiState, tab: Int, onSelect: (Int) -> Unit, onEvent: (Event) -> Unit) {
    var settings by rememberSaveable { mutableStateOf(false) }
    var confirmClear by rememberSaveable { mutableStateOf(false) }
    val running = state.toolActivities.count { it.status == "running" }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        val size = SegmentControlDefaults.Regular
        SegmentControl(
            modifier = Modifier.width(532.dp).height(size.height),
            cornerRadius = size.containerCornerRadius(),
        ) {
            listOf("对话", if (running == 0) "任务" else "任务 · $running", "角色", "空间", "CLI").forEachIndexed { index, label ->
                SegmentItem(
                    selected = tab == index,
                    onClick = { onSelect(index) },
                    title = { Text(label) },
                    contentPadding = size.itemContentPadding(),
                    textStyle = size.textStyle(),
                )
            }
        }
        Spacer(Modifier.weight(1f))
        if (tab < 2 && (state.transcripts.isNotEmpty() || state.toolActivities.isNotEmpty())) {
            IconButton(onClick = { confirmClear = true }) { VoiceIcon(Glyph.Clear, "清空记录") }
        }
        IconButton(onClick = { settings = true }) { VoiceIcon(Glyph.Sliders, "连接设置") }
    }

    if (confirmClear) {
        AlertDialog(
            onDismissRequest = { confirmClear = false },
            title = { Text("清空本次记录？") },
            content = { Text("将移除对话和任务记录。正在执行的任务会继续运行。") },
            buttons = {
                DialogActions("清空", true, { confirmClear = false }) {
                    onEvent(Event.ClearFeedClicked)
                    confirmClear = false
                }
            },
        )
    }
    if (settings) {
        var address by rememberSaveable(state.serverAddress) { mutableStateOf(state.serverAddress) }
        val locked = state.pcConnected || state.phase == ConnectionPhase.CONNECTING ||
            state.phase == ConnectionPhase.PAIRING
        val valid = BridgeVoiceRepository.normalizeWebSocketUrl(address) != null
        AlertDialog(
            onDismissRequest = { settings = false },
            title = { Text("连接设置") },
            content = {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    if (!locked) DiscoveredComputers { address = it }
                    Text("电脑地址", style = PicoTheme.typography.labelMedium)
                    TextField(
                        value = address,
                        onValueChange = { address = it },
                        modifier = Modifier.fillMaxWidth(),
                        enabled = !locked,
                        isError = !valid,
                        placeholder = { Text("192.168.1.10:8765") },
                    )
                    Text(
                        when {
                            locked -> "断开连接后可以修改地址。"
                            !valid -> "请输入有效的主机名或 IP 地址和端口。"
                            else -> "请在电脑上启动语音服务，并确保头显可以访问这台电脑。"
                        },
                        color = PicoTheme.colorScheme.labelSecondary,
                        style = PicoTheme.typography.bodyMediumMultiline,
                    )
                    Text(
                        if (state.isPaired) {
                            "已与此电脑配对（凭据存于系统安全存储）。"
                        } else {
                            "尚未配对，连接时需在 Windows 控制中心核对配对码并同意。"
                        },
                        color = PicoTheme.colorScheme.labelSecondary,
                        style = PicoTheme.typography.bodyMediumMultiline,
                    )
                    if (state.isPaired && !locked) {
                        Button(
                            onClick = { onEvent(Event.UnpairClicked) },
                            size = ButtonDefaults.Small,
                        ) {
                            Text("解除本地配对")
                        }
                    }
                }
            },
            buttons = {
                if (locked) {
                    Button(onClick = { settings = false }) { Text("完成") }
                } else {
                    DialogActions("保存", valid, { settings = false }) {
                        onEvent(Event.ServerAddressChanged(address.trim()))
                        settings = false
                    }
                }
            },
        )
    }
}

@Composable
private fun DialogActions(label: String, enabled: Boolean, dismiss: () -> Unit, confirm: () -> Unit) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Button(onClick = dismiss, modifier = Modifier.weight(1f)) { Text("取消") }
        Button(onClick = confirm, enabled = enabled, modifier = Modifier.weight(1f)) { Text(label) }
    }
}
