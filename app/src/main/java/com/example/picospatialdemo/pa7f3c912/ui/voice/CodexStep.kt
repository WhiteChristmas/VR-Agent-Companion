package com.example.picospatialdemo.pa7f3c912.ui.voice

// Keep commands, file paths and model text off the floating subtitle.
private val testCommand = Regex("""\b(pytest|unittest|test\w*|check)\b|--test\b""")
private val buildCommand = Regex("""\b(assemble\w*|build|compile\w*)\b""")
private val gitQuery = Regex("""\bgit\s+(status|log|diff|show)\b""")

internal fun codexStep(summary: String): String? {
    val latest = summary.lineSequence().drop(1).firstOrNull() ?: return null
    val action = latest.substringBefore(" · ")
    if (action.startsWith("命令失败")) return "命令报错，任务仍在运行"
    return when (action) {
        "执行中" -> {
            val command = latest.substringAfter(" · ").lowercase()
            when {
                testCommand.containsMatchIn(command) -> "正在跑测试"
                buildCommand.containsMatchIn(command) -> "正在构建"
                gitQuery.containsMatchIn(command) -> "正在检查仓库"
                else -> "正在执行命令"
            }
        }
        "正在修改", "已修改" -> action + "文件"
        "命令结束", "整理答复" -> action
        "Codex 已开始分析" -> "正在分析"
        else -> null
    }
}
