package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import androidx.compose.foundation.layout.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.example.picospatialdemo.pa7f3c912.ui.voice.CompanionRole
import com.example.picospatialdemo.pa7f3c912.ui.voice.AvatarAsset
import com.example.picospatialdemo.pa7f3c912.ui.voice.ModelPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.modelLabel
import com.example.picospatialdemo.pa7f3c912.ui.voice.Event
import com.example.picospatialdemo.pa7f3c912.ui.voice.Headwear
import com.example.picospatialdemo.pa7f3c912.ui.voice.MAX_CHARACTER_HEIGHT_M
import com.example.picospatialdemo.pa7f3c912.ui.voice.MIN_CHARACTER_HEIGHT_M
import com.example.picospatialdemo.pa7f3c912.ui.voice.SizePreset
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceUiState
import com.pico.spatial.ui.design.*
import kotlin.math.abs
import kotlin.math.roundToInt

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
            CompanionRole.WHALE -> "大肥鱼 · 蓝发鲸鱼娘，推理写代码很认真，私下爱干饭也爱摸鱼；千万别当面叫她大肥鱼。"
            CompanionRole.DRAGON -> "龙娘 · 嘴硬心软的小研究员。被夸时，尾巴总会先出卖她。"
        }, style = PicoTheme.typography.bodyLarge)
        val model = state.stageModel
        val description = when {
            model?.phase != ModelPhase.READY || model.fallback -> model.modelLabel()
            model.asset == AvatarAsset.WHALE_PORTRAIT -> when (model.whale?.vrm) {
                true -> "${model.modelLabel()} · 上善无形 / ZipZipPipe / ニケ (Nike)"
                false -> "大肥鱼 · 上善无形 / ZipZipPipe / AI Girls 3D"
                null -> "大肥鱼 · 原画 上善无形 / 设计 ZipZipPipe"
            }
            model.asset == AvatarAsset.DRAGON_PORTRAIT -> "设计 ZipZipPipe · 3D 改编 AI Girls 3D"
            else -> "动作会随对话、心情和任务进度自动变化。"
        }
        Text(description, style = PicoTheme.typography.bodySmall,
            color = colors.labelSecondary)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("拖动调整位置 · 双击回中 · 长按抱抱", style = PicoTheme.typography.bodySmall,
                modifier = Modifier.weight(1f), color = colors.labelSecondary)
            ToggleButton(checked = state.followUserGaze, size = ToggleButtonDefaults.Small,
                onCheckedChange = { send(Event.FollowUserGaze(it)) }) { Text("眼神头部跟随") }
            ToggleButton(checked = state.breakReminders, size = ToggleButtonDefaults.Small,
                onCheckedChange = { send(Event.BreakReminders(it)) }) { Text("25 分钟休息提醒") }
        }
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("角色尺寸", style = PicoTheme.typography.titleSmall, modifier = Modifier.weight(1f))
                val sizeLabel = "${(state.characterHeightM * 100).roundToInt()} cm" +
                    if (state.characterHeightM >= 1.55f) " · 等身" else ""
                Text(sizeLabel, style = PicoTheme.typography.bodySmall, color = colors.labelSecondary)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for (preset in SizePreset.entries) {
                    val cm = (preset.meters * 100).roundToInt()
                    ToggleButton(
                        checked = abs(state.characterHeightM - preset.meters) < 0.04f,
                        size = ToggleButtonDefaults.Small,
                        onCheckedChange = { send(Event.ChangeCharacterHeight(preset.meters)) },
                    ) { Text("${preset.title} ${cm}cm") }
                }
            }
            Slider(
                value = state.characterHeightM,
                valueRange = MIN_CHARACTER_HEIGHT_M..MAX_CHARACTER_HEIGHT_M,
                onValueChange = { send(Event.ChangeCharacterHeight(it)) },
                modifier = Modifier.fillMaxWidth(),
            )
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
