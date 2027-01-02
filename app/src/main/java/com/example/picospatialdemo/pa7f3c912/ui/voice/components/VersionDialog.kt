package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import android.content.ClipData
import android.content.ClipboardManager
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.example.picospatialdemo.pa7f3c912.ui.voice.ModelPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceUiState
import com.example.picospatialdemo.pa7f3c912.ui.voice.modelDigest
import com.example.picospatialdemo.pa7f3c912.ui.voice.versionDiagnostics
import com.pico.spatial.ui.design.Button
import com.pico.spatial.ui.design.PicoTheme
import com.pico.spatial.ui.design.Text
import com.pico.spatial.ui.design.windows.AlertDialog
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

@Composable
internal fun VersionDialog(state: VoiceUiState, dismiss: () -> Unit) {
    val context = LocalContext.current
    val model = state.stageModel
    val loaded = model?.takeIf { it.phase == ModelPhase.READY }?.asset
    var digest by remember(loaded) { mutableStateOf<String?>(null) }
    LaunchedEffect(loaded) {
        if (loaded != null) {
            digest = try {
                withContext(Dispatchers.IO) {
                    context.assets.open(loaded.file).use { modelDigest(it) }
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                ""
            }
        }
    }
    val summary = remember(state.role, model, digest) { versionDiagnostics(state.role, model, digest) }
    var copyResult by remember(summary) { mutableStateOf("复制诊断") }
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text("版本与模型") },
        content = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(summary, style = PicoTheme.typography.bodyMediumMultiline)
                Text("复制以上信息以核对版本。摘要取前 12 位，不含设备标识或对话。",
                    color = PicoTheme.colorScheme.labelSecondary, style = PicoTheme.typography.bodySmall)
            }
        },
        buttons = {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Button(onClick = dismiss, modifier = Modifier.weight(1f)) { Text("关闭") }
                Button(
                    enabled = loaded == null || digest != null,
                    modifier = Modifier.weight(1f),
                    onClick = {
                        copyResult = runCatching {
                            val clipboard = checkNotNull(context.getSystemService(ClipboardManager::class.java))
                            clipboard.setPrimaryClip(ClipData.newPlainText("Space Agent Companion", summary))
                            "已复制"
                        }.getOrDefault("复制失败，重试")
                    },
                ) { Text(copyResult) }
            }
        },
    )
}
