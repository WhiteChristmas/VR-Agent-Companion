package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import androidx.compose.foundation.layout.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.example.picospatialdemo.pa7f3c912.ui.voice.CompanionRole
import com.example.picospatialdemo.pa7f3c912.ui.voice.Event
import com.example.picospatialdemo.pa7f3c912.ui.voice.Headwear
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceUiState
import com.pico.spatial.ui.design.*

@Composable
internal fun MotionPanel(state: VoiceUiState, send: (Event) -> Unit, modifier: Modifier) {
    val colors = PicoTheme.colorScheme
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("角色", style = PicoTheme.typography.headlineLarge)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for (role in CompanionRole.entries) {
                ToggleButton(checked = state.role == role, size = ToggleButtonDefaults.Small,
                    onCheckedChange = { send(Event.ChangeRole(role)) }) { Text(role.title) }
            }
        }
        Text(when (state.role) {
            CompanionRole.NAIWA -> "奶蛙 · 慢半拍的开心果，最擅长用圆肚皮接住你的烦恼。"
            CompanionRole.WHALE -> "大肥鱼 · 爱刨根问底，也爱白米饭。累了就陪你漂一会儿。"
            CompanionRole.DRAGON -> "龙娘 · 嘴硬心软的小研究员。被夸时，尾巴总会先出卖她。"
        }, style = PicoTheme.typography.bodyLarge)
        val assets = androidx.compose.ui.platform.LocalContext.current.assets
        val portrait = remember(state.role) { "${state.role.id}-portrait.glb" in assets.list("").orEmpty() }
        val description = when {
            portrait && state.role == CompanionRole.WHALE -> "自动动作 · 上善无形 / ZipZipPipe / AI Girls 3D"
            portrait -> "静态 · ZipZipPipe / AI Girls 3D"
            else -> "动作会随对话、心情和任务进度自动变化。"
        }
        Text(description, style = PicoTheme.typography.bodySmall,
            color = colors.labelSecondary)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("拖动调整位置 · 双击回中 · 长按抱抱", style = PicoTheme.typography.bodySmall,
                modifier = Modifier.weight(1f), color = colors.labelSecondary)
            ToggleButton(checked = state.breakReminders, size = ToggleButtonDefaults.Small,
                onCheckedChange = { send(Event.BreakReminders(it)) }) { Text("25 分钟休息提醒") }
        }
        if (state.role == CompanionRole.NAIWA) {
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                val outfit = state.outfit
                ToggleButton(checked = outfit.studio, size = ToggleButtonDefaults.Small,
                    onCheckedChange = { send(Event.ChangeOutfit(outfit.copy(studio = it))) }) {
                    Text("迷你工作室")
                }
                Spacer(Modifier.weight(1f))
                val size = SegmentControlDefaults.Regular
                SegmentControl(modifier = Modifier.width(340.dp).height(size.height),
                    cornerRadius = size.containerCornerRadius()) {
                    for (piece in Headwear.entries) {
                        SegmentItem(selected = outfit.headwear == piece,
                            onClick = { send(Event.ChangeOutfit(outfit.copy(headwear = piece))) },
                            title = { Text(piece.title) },
                            contentPadding = size.itemContentPadding(), textStyle = size.textStyle())
                    }
                }
            }
        }
    }
}
