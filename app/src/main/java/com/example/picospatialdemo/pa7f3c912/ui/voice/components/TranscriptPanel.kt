package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.domain.model.SpeakerRole
import com.example.picospatialdemo.pa7f3c912.domain.model.ToolActivity
import com.example.picospatialdemo.pa7f3c912.domain.model.TranscriptMessage
import com.example.picospatialdemo.pa7f3c912.ui.voice.Event
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceUiState
import com.pico.spatial.ui.design.Button
import com.pico.spatial.ui.design.ButtonDefaults
import com.pico.spatial.ui.design.PicoTheme
import com.pico.spatial.ui.design.Text

@Composable
fun TranscriptPanel(state: VoiceUiState, showTasks: Boolean, onEvent: (Event) -> Unit, modifier: Modifier = Modifier,
                    openConsole: (String) -> Unit) {
    val chatScroll = rememberLazyListState()
    val taskScroll = rememberLazyListState()
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (state.phase == ConnectionPhase.PAIRING && state.pairingCode.isNotBlank()) {
            Text(
                state.statusDetail,
                modifier = Modifier.fillMaxWidth(),
                style = PicoTheme.typography.bodyMediumMultiline,
                color = PicoTheme.colorScheme.labelSecondary,
            )
        }
        if (state.phase == ConnectionPhase.ERROR || state.phase == ConnectionPhase.VOICE_ERROR) {
            Text(
                state.statusDetail,
                modifier = Modifier.fillMaxWidth()
                    .background(PicoTheme.colorScheme.error.copy(alpha = .12f), RoundedCornerShape(16.dp))
                    .padding(14.dp),
                style = PicoTheme.typography.bodyMediumMultiline,
                maxLines = 3,
                overflow = TextOverflow.Ellipsis,
            )
        }
        when {
            showTasks && state.toolActivities.isEmpty() -> {
                Column(
                    Modifier.fillMaxSize(),
                    verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterVertically),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    VoiceIcon(Glyph.Tasks, tint = PicoTheme.colorScheme.interaction)
                    Text("还没有任务", style = PicoTheme.typography.titleLarge)
                    Text("让${state.characterName}查看文件或运行测试后，就能在这里看进度。", color = PicoTheme.colorScheme.labelSecondary)
                }
            }
            showTasks -> LazyColumn(
                state = taskScroll,
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                items(state.toolActivities.asReversed(), key = { it.id }) { ToolCard(it, openConsole) }
            }
            state.transcripts.isEmpty() -> Welcome(state) { onEvent(Event.DraftTextChanged(it)) }
            else -> LazyColumn(
                modifier = Modifier.fillMaxSize(),
                state = chatScroll,
                reverseLayout = true,
                verticalArrangement = Arrangement.spacedBy(14.dp, Alignment.Bottom),
            ) {
                items(state.transcripts.asReversed(), key = { it.id }) { TranscriptBubble(it, state.characterName) }
            }
        }
    }
}

@Composable
private fun Welcome(state: VoiceUiState, onPick: (String) -> Unit) {
    val colors = PicoTheme.colorScheme
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterVertically),
    ) {
        item {
            Text("嗨，我是${state.characterName}", style = PicoTheme.typography.headlineLarge)
            Text(
                when {
                    state.localAgent && !state.audioInput -> "语音识别不可用，打字也可以和我聊。"
                    state.localAgent && !state.isMuted -> "试试说“记住我喜欢简短回答”，也可以说“查看记忆”。"
                    state.phase == ConnectionPhase.CONNECTED && state.isMuted -> "麦克风已静音，打字也可以和我聊。"
                    state.phase == ConnectionPhase.CONNECTED -> "我在听。今天想一起做点什么？"
                    state.phase == ConnectionPhase.PAIRING ->
                        if (state.pairingCode.isNotBlank()) "配对码 ${state.pairingCode}，请在 Windows 控制中心确认配对。"
                        else "正在等待 Windows 控制中心确认配对。"
                    state.phase == ConnectionPhase.CONNECTING -> "正在连接电脑，你可以先选一条消息。"
                    state.pcConnected -> "电脑已连接，语音恢复后就能继续聊。"
                    !state.hasMicPermission -> "连接电脑就能打字聊天，想说话时再启用语音。"
                    else -> "连接电脑后，直接说话，或选一条消息试试。"
                },
                modifier = Modifier.padding(top = 6.dp, bottom = 14.dp),
                style = PicoTheme.typography.bodyLargeMultiline,
                color = colors.labelSecondary,
            )
        }
        if (state.localAgent) {
            item { Suggestion(Glyph.Wave, "${state.characterName}，你是谁", onPick) }
        }
        item { Suggestion(Glyph.Folder, "带我了解一下这个项目", onPick) }
        item { Suggestion(Glyph.Code, "帮我看看最近改了哪些代码", onPick) }
        item { Suggestion(Glyph.Tasks, "运行单元测试，告诉我结果", onPick) }
    }
}

@Composable
private fun Suggestion(icon: Glyph, text: String, onPick: (String) -> Unit) {
    val colors = PicoTheme.colorScheme
    Button(
        modifier = Modifier.fillMaxWidth().height(60.dp),
        onClick = { onPick(text) },
        shape = RoundedCornerShape(18.dp),
        colors = ButtonDefaults.buttonColors(containerColor = colors.fillTertiary, contentColor = colors.labelPrimary),
    ) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(14.dp),
            verticalAlignment = Alignment.CenterVertically) {
            VoiceIcon(icon, tint = colors.interaction)
            Text(text, style = PicoTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
            VoiceIcon(Glyph.Insert, tint = colors.labelSecondary)
        }
    }
}

@Composable
private fun TranscriptBubble(message: TranscriptMessage, characterName: String) {
    val colors = PicoTheme.colorScheme
    val mine = message.role == SpeakerRole.USER
    if (message.role == SpeakerRole.SYSTEM) {
        Text(message.text, style = PicoTheme.typography.bodyMediumMultiline, color = colors.alert)
        return
    }
    Column(Modifier.fillMaxWidth(), horizontalAlignment = if (mine) Alignment.End else Alignment.Start) {
        if (!mine) {
            Text(characterName, color = colors.interaction, style = PicoTheme.typography.labelMedium,
                modifier = Modifier.padding(start = 4.dp, bottom = 5.dp))
        }
        Text(
            message.text,
            modifier = Modifier.widthIn(max = 530.dp)
                .background(
                    if (mine) colors.interaction.copy(alpha = .22f) else colors.fillTertiary,
                    if (mine) RoundedCornerShape(20.dp, 6.dp, 20.dp, 20.dp)
                    else RoundedCornerShape(6.dp, 20.dp, 20.dp, 20.dp),
                )
                .padding(horizontal = 18.dp, vertical = 12.dp),
            style = PicoTheme.typography.bodyLargeMultiline,
            color = colors.labelPrimary,
        )
    }
}

@Composable
private fun ToolCard(tool: ToolActivity, openConsole: (String) -> Unit) {
    val colors = PicoTheme.colorScheme
    val (label, tint) = when (tool.status) {
        "awaiting_approval" -> "等待确认" to colors.alert
        "running" -> "执行中" to colors.alert
        "error" -> "执行失败" to colors.error
        "cancelled" -> "已停止" to colors.labelSecondary
        "unknown" -> "结果未知" to colors.labelSecondary
        "done" -> "已完成" to colors.interaction
        else -> tool.status to colors.labelSecondary
    }
    val title = when (tool.name) {
        "local_time" -> "查询本地时间"
        "run_codex_task" -> "Codex 编程"
        "run_dev_command" -> "执行命令"
        "read_workspace_file" -> "读取文件"
        "list_workspace_files" -> "浏览目录"
        "open_on_pc" -> "在电脑上打开"
        else -> tool.name
    }
    Column(
        modifier = Modifier.fillMaxWidth().background(colors.fillTertiary, RoundedCornerShape(18.dp)).padding(18.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(title, style = PicoTheme.typography.titleSmall, modifier = Modifier.weight(1f))
            Text(label, style = PicoTheme.typography.labelMedium, color = tint)
            if (tool.name == "run_codex_task") {
                Spacer(Modifier.width(12.dp))
                Button(onClick = { openConsole(tool.callId) }, size = ButtonDefaults.Small) { Text("查看 CLI") }
            }
        }
        if (tool.summary.isNotBlank()) {
            var expanded by rememberSaveable(tool.id) { mutableStateOf(false) }
            val long = tool.summary.length > 120 || tool.summary.count { it == '\n' } >= 4
            Text(
                tool.summary,
                style = PicoTheme.typography.bodyMediumMultiline,
                color = colors.labelSecondary,
                maxLines = if (expanded || !long) Int.MAX_VALUE else 4,
                overflow = TextOverflow.Ellipsis,
            )
            if (long) {
                Button(onClick = { expanded = !expanded }, size = ButtonDefaults.Small) {
                    Text(if (expanded) "收起" else "查看详情")
                }
            }
        }
    }
}
