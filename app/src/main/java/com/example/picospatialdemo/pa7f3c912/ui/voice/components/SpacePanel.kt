package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import android.content.Context
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.net.Uri
import android.util.Base64
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.paint
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.painter.BitmapPainter
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceUiState
import com.pico.spatial.ui.design.*
import com.pico.spatial.ui.design.windows.AlertDialog
import kotlinx.coroutines.*
import java.io.ByteArrayOutputStream

internal fun lightSummary(pixels: IntArray, width: Int): String {
    val totals = LongArray(3)
    val counts = IntArray(3)
    pixels.forEachIndexed { i, color ->
        val column = i % width * 3 / width
        totals[column] += ((color shr 16 and 255) * 21 + (color shr 8 and 255) * 72 + (color and 255) * 7) / 100
        counts[column]++
    }
    val levels = totals.mapIndexed { i, total -> total / counts[i].coerceAtLeast(1) }
    val brightness = when {
        levels.average() < 70 -> "偏暗"
        levels.average() > 185 -> "明亮"
        else -> "亮度适中"
    }
    val position = when {
        levels.max() - levels.min() < 20 -> "光线均匀"
        else -> listOf("左侧", "中间", "右侧")[levels.indexOf(levels.max())] + "较亮"
    }
    return "本机分析 · $brightness · $position"
}

internal data class Picture(val bitmap: Bitmap, val jpeg: String, val summary: String)

private fun readPicture(context: Context, uri: Uri): Picture {
    require(uri.scheme == "content")
    val source = ImageDecoder.createSource(context.contentResolver, uri)
    return decodePicture(source)
}

internal fun decodePicture(source: ImageDecoder.Source): Picture {
    val bitmap = ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
        val w = info.size.width
        val h = info.size.height
        require(w >= 3 && h >= 3 && w.toLong() * h <= 80_000_000L)
        val scale = minOf(1.0, 1024.0 / maxOf(w, h))
        decoder.setTargetSize(maxOf(3, (w * scale).toInt()), maxOf(3, (h * scale).toInt()))
        decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
    }
    val output = ByteArrayOutputStream()
    check(bitmap.compress(Bitmap.CompressFormat.JPEG, 82, output))
    require(output.size() <= 1_040_000)
    val sample = Bitmap.createScaledBitmap(bitmap, 48, 36, true)
    val pixels = IntArray(48 * 36)
    sample.getPixels(pixels, 0, 48, 0, 0, 48, 36)
    return Picture(bitmap, Base64.encodeToString(output.toByteArray(), Base64.NO_WRAP), lightSummary(pixels, 48))
}

@Composable
internal fun SpacePanel(state: VoiceUiState, modifier: Modifier, send: (String, String) -> Boolean) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val colors = PicoTheme.colorScheme
    var picture by remember { mutableStateOf<Picture?>(null) }
    var message by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(false) }
    var question by remember { mutableStateOf("请描述图中物体的相对位置和遮挡关系。") }
    var confirm by remember(state.serverAddress, state.visionModel, state.phase) { mutableStateOf(false) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            loading = true
            picture = null
            message = ""
            scope.launch {
                try {
                    picture = withContext(Dispatchers.IO) { readPicture(context, uri) }
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    message = "读取失败，请选一张较小的图片。"
                } finally {
                    loading = false
                }
            }
        }
    }
    val selected = picture
    val ready = state.phase == ConnectionPhase.CONNECTED && state.visionModel.isNotBlank()
    Column(modifier.fillMaxWidth().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("窗口视角 · ${state.viewpoint}     场景 · " +
            if (state.role.id == "naiwa" && state.outfit.studio) "迷你工作室" else "悬浮舞台", style = PicoTheme.typography.labelMedium)
        Text("空间看图", style = PicoTheme.typography.titleMedium)
        Text("选择房间照片或屏幕截图。本机先分析明暗，确认发送后才交给视觉模型。",
            style = PicoTheme.typography.bodyMediumMultiline, color = colors.labelSecondary)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(enabled = !loading, onClick = {
                runCatching { picker.launch("image/*") }.onFailure {
                    message = "系统没有可用的图片选择器。"
                }
            }) { Text(if (loading) "读取中" else if (selected == null) "选择图片" else "重新选择") }
            if (selected != null) {
                Button(onClick = { picture = null; message = "" }) { Text("移除") }
                Text(selected.summary, style = PicoTheme.typography.bodySmall)
            }
        }
        if (message.isNotEmpty()) Text(message, color = colors.error)
        if (selected != null) {
            val painter = remember(selected) { BitmapPainter(selected.bitmap.asImageBitmap()) }
            Box(Modifier.fillMaxWidth().height(125.dp).paint(painter, contentScale = ContentScale.Fit))
            TextField(value = question, onValueChange = { if (it.length <= 500) question = it },
                modifier = Modifier.fillMaxWidth(), placeholder = { Text("想了解图片里的什么？") })
            if (ready) {
                Button(enabled = question.isNotBlank(), onClick = { confirm = true }) { Text("向模型提问") }
            } else {
                Text("连接配置了图像模型的 Agent 后可提问。", color = colors.labelSecondary)
            }
        }
    }
    if (confirm && selected != null && ready) {
        AlertDialog(
            onDismissRequest = { confirm = false },
            title = { Text("发送这张图片和问题？") },
            content = { Text("图片会经 ${state.serverAddress} 转发给 ${state.visionModel}，可能使用云端服务。请先检查画面中的个人信息。") },
            buttons = {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Button(onClick = { confirm = false }) { Text("取消") }
                    Button(onClick = {
                        confirm = false
                        if (!send(question.trim(), selected.jpeg)) message = "未发送，请检查连接后重试。"
                    }) { Text("确认发送") }
                }
            },
        )
    }
}
