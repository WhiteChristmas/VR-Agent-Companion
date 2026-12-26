package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.Event
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceUiState
import com.pico.spatial.ui.design.*
import com.pico.spatial.ui.design.windows.AlertDialog
import kotlinx.coroutines.delay

@Composable
internal fun ConsolePanel(
    state: VoiceUiState,
    selected: String,
    select: (String) -> Unit,
    send: (Event) -> Unit,
    modifier: Modifier = Modifier,
) {
    val colors = PicoTheme.colorScheme
    val jobs = state.toolActivities.filter { it.name == "run_codex_task" }
    val job = state.consoleTask(selected)
    DisposableEffect(Unit) {
        onDispose { send(Event.CloseConsole) }
    }
    if (job == null) {
        Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterVertically),
            horizontalAlignment = Alignment.CenterHorizontally) {
            VoiceIcon(Glyph.Code, tint = colors.interaction)
            Text("Codex CLI", style = PicoTheme.typography.titleLarge)
            Text("在对话里让 Codex 检查项目，执行记录会显示在这里。", color = colors.labelSecondary)
        }
        return
    }
    LaunchedEffect(job.callId, selected) {
        if (selected != job.callId) select(job.callId)
    }
    val index = jobs.indexOf(job)
    val running = job.status in setOf("running", "awaiting_approval")
    val connected = job.cli && state.phase == ConnectionPhase.CONNECTED
    var mode by remember(job.id) { mutableStateOf("console") }
    var follow by remember(job.id, mode) { mutableStateOf(true) }
    var confirm by remember(job.id) { mutableStateOf(false) }
    var query by remember(job.id, mode) { mutableStateOf("") }
    val scroll = key(job.id, mode) { rememberLazyListState() }
    LaunchedEffect(scroll) {
        snapshotFlow { scroll.firstVisibleItemIndex > 0 || scroll.firstVisibleItemScrollOffset > 0 }
            .collect { if (it && scroll.isScrollInProgress) follow = false }
    }
    val page = state.console?.takeIf { it.callId == job.callId && it.mode == mode }
    LaunchedEffect(job.id, connected, mode, follow, running) {
        if (!connected || !follow) return@LaunchedEffect
        do {
            send(Event.ReadConsole(job.callId, mode))
            if (running) delay(900)
        } while (running)
    }
    val content = when {
        job.expired -> "电脑端日志已过期或服务已重启。任务结果仍保留在下方。"
        !connected -> if (state.phase != ConnectionPhase.CONNECTED) "连接已断开。" else "此任务仅有摘要，请使用新版电脑端的本地 Agent。"
        page == null || page.version == -1L -> "正在读取…"
        page.text.isNotEmpty() -> page.text
        running -> "等待 Codex 输出…"
        else -> "此视图暂无输出。"
    }
    val rows = remember(content, query) {
        content.lineSequence().filter { query.isBlank() || it.contains(query, ignoreCase = true) }
            .flatMap { it.ifEmpty { " " }.chunked(480).asSequence() }.toList().ifEmpty { listOf("没有匹配内容") }
    }
    LaunchedEffect(job.id, mode, page?.version, follow, query) {
        if (follow) scroll.scrollToItem(0)
    }
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(onClick = { select(jobs[index - 1].callId) }, enabled = index > 0, size = ButtonDefaults.Small) { Text("上一个") }
            val status = when (job.status) {
                "awaiting_approval" -> "等待确认"
                "done" -> "已完成"
                "error" -> "执行失败"
                "cancelled" -> "已停止"
                "running" -> "执行中"
                else -> "结果未知"
            }
            Text("Codex  ${index + 1}/${jobs.size} · $status", modifier = Modifier.weight(1f),
                style = PicoTheme.typography.titleSmall, color = if (job.status == "error") colors.error else colors.labelPrimary)
            Button(onClick = { select(jobs[index + 1].callId) }, enabled = index < jobs.lastIndex, size = ButtonDefaults.Small) { Text("下一个") }
            if (connected && running) Button(onClick = { confirm = true }, size = ButtonDefaults.Small) { Text("停止任务") }
        }
        if (connected) {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                val size = SegmentControlDefaults.Regular
                SegmentControl(modifier = Modifier.weight(1f).height(size.height), cornerRadius = size.containerCornerRadius()) {
                    listOf("console" to "终端", "stdout" to "原始 JSONL", "stderr" to "标准错误").forEach { (id, label) ->
                        SegmentItem(selected = mode == id, onClick = { mode = id }, title = { Text(label) },
                            contentPadding = size.itemContentPadding(), textStyle = size.textStyle())
                    }
                }
                Button(onClick = { follow = !follow }, size = ButtonDefaults.Small) {
                    Text(if (follow) "暂停跟随" else "跟随最新")
                }
            }
            TextField(value = query, onValueChange = { query = it.take(128) },
                modifier = Modifier.fillMaxWidth(), placeholder = { Text("筛选当前输出") })
        }
        LazyColumn(state = scroll, reverseLayout = true,
            modifier = Modifier.weight(1f).fillMaxWidth().background(colors.fillTertiary, RoundedCornerShape(16.dp)).padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp, Alignment.Top)) {
            items(rows.asReversed()) { line ->
                Text(line, style = PicoTheme.typography.bodyMediumMultiline,
                    color = when {
                        mode == "stderr" || "failed" in line -> colors.error
                        line.startsWith("$ ") -> colors.interaction
                        else -> colors.labelPrimary
                    })
            }
        }
        Text(job.summary, style = PicoTheme.typography.bodySmall, maxLines = 2, color = colors.labelSecondary)
    }
    if (confirm && running && connected) {
        AlertDialog(onDismissRequest = { confirm = false }, title = { Text("停止这个 Codex 任务？") },
            content = { Text("已完成的文件修改会保留。") },
            buttons = {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Button(onClick = { confirm = false }) { Text("继续运行") }
                    Button(onClick = { confirm = false; send(Event.ReadConsole(job.callId, mode, cancel = true)) }) { Text("停止任务") }
                }
            })
    }
}
