package com.example.picospatialdemo.pa7f3c912.ui.voice

import com.example.picospatialdemo.pa7f3c912.BuildConfig
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import java.io.InputStream
import java.security.MessageDigest

/** Read on demand only. Never load an entire mesh or textures into an extra buffer. */
internal suspend fun modelDigest(input: InputStream): String {
    val digest = MessageDigest.getInstance("SHA-256")
    val buffer = ByteArray(64 * 1024)
    val context = currentCoroutineContext()
    while (true) {
        context.ensureActive()
        val count = input.read(buffer)
        if (count < 0) break
        digest.update(buffer, 0, count)
    }
    return digest.digest().take(6).joinToString("") { "%02x".format(it.toInt() and 255) }
}

// The clipboard takes this exact allowlisted text, never statusDetail, the scene, or a device ID.
internal fun versionDiagnostics(
    role: CompanionRole,
    model: StageModel?,
    digest: String?,
    revision: String = BuildConfig.SOURCE_REVISION,
    tree: String = BuildConfig.SOURCE_TREE,
): String = buildString {
    val commit = revision.takeIf { it.matches(Regex("[a-f0-9]{12}")) }
    val changes = when {
        commit == null -> ""
        tree == "clean" -> " · 已提交"
        tree == "dirty" -> " · 含本地修改"
        else -> " · 修改状态未知"
    }
    appendLine("PICO  ${BuildConfig.VERSION_NAME}（${BuildConfig.VERSION_CODE}）· ${if (BuildConfig.DEBUG) "调试版" else "发布版"}")
    appendLine("源码  ${commit ?: "未知"}$changes")
    appendLine("所选角色  ${role.title}")
    append("舞台  ${model.modelLabel()}")
    if (model?.phase == ModelPhase.READY) {
        val fingerprint = when {
            digest == null -> "读取中…"
            digest.matches(Regex("[a-f0-9]{12}")) -> digest
            else -> "未知"
        }
        append("\n${model.asset.file} · SHA-256  $fingerprint")
    }
}
