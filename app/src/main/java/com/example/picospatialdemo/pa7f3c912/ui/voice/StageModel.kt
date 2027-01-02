package com.example.picospatialdemo.pa7f3c912.ui.voice

/** Names are fixed application resources. A diagnostic must never contain arbitrary asset metadata. */
enum class AvatarAsset(val file: String, val title: String) {
    WHALE_PORTRAIT("whale-portrait.glb", "大肥鱼 · 精修"),
    DRAGON_PORTRAIT("dragon-portrait.glb", "白龙娘"),
    WHALE("whale.glb", "大肥鱼 · 基础"),
    DRAGON("dragon.glb", "青绿龙娘"),
    NAIWA_PORTRAIT("naiwa-portrait.glb", "奶蛙 · 肖像"),
    CLASSIC("naiwa-animated.glb", "奶蛙 · 经典"),
    CLASSIC_ZERO("naiwa-animated-0.glb", "奶蛙 · 经典"),
    CAP("naiwa-animated-1.glb", "奶蛙 · 绒帽"),
    PHONES("naiwa-animated-2.glb", "奶蛙 · 耳机"),
    STUDIO("naiwa-animated-3.glb", "奶蛙 · 经典工作室"),
    STUDIO_CAP("naiwa-animated-4.glb", "奶蛙 · 绒帽工作室"),
    STUDIO_PHONES("naiwa-animated-5.glb", "奶蛙 · 耳机工作室"),
    REFINED("naiwa-refined.glb", "奶蛙 · 精修静态"),
    BASIC("naiwa.glb", "奶蛙 · 基础静态"),
}

enum class ModelPhase { LOADING, READY, FAILED }

data class StageModel(
    val asset: AvatarAsset,
    val fallback: Boolean,
    val phase: ModelPhase = ModelPhase.LOADING,
    val whale: WhaleInfo? = null,
)

data class WhaleInfo(val version: String?, val vrm: Boolean?)

internal fun whaleVersion(remaster: String?): String? =
    remaster?.let { Regex("""Whale portrait study ([0-9]{1,3}(?:\.[0-9]{1,3})?)""").matchEntire(it)?.groupValues?.get(1) }

/** Try a failed outfit's base rig before falling back to static art. Never retry a failed file. */
internal fun selectStageModel(
    role: CompanionRole,
    outfit: Outfit,
    files: Set<String>,
    failed: Set<AvatarAsset>,
): StageModel {
    val portrait = when (role) {
        CompanionRole.WHALE -> AvatarAsset.WHALE_PORTRAIT
        CompanionRole.DRAGON -> AvatarAsset.DRAGON_PORTRAIT
        CompanionRole.NAIWA -> AvatarAsset.NAIWA_PORTRAIT
    }
    val variant = when (role) {
        CompanionRole.WHALE -> AvatarAsset.WHALE
        CompanionRole.DRAGON -> AvatarAsset.DRAGON
        CompanionRole.NAIWA -> when (outfit.frame.toInt()) {
            1 -> AvatarAsset.CAP
            2 -> AvatarAsset.PHONES
            3 -> AvatarAsset.STUDIO
            4 -> AvatarAsset.STUDIO_CAP
            5 -> AvatarAsset.STUDIO_PHONES
            else -> AvatarAsset.CLASSIC_ZERO
        }
    }
    val candidates = listOf(portrait, variant, AvatarAsset.CLASSIC, AvatarAsset.REFINED, AvatarAsset.BASIC)
    val chosen = candidates.firstOrNull { it.file in files && it !in failed }
        ?: return StageModel(AvatarAsset.BASIC, fallback = true, phase = ModelPhase.FAILED)
    val fallback = failed.isNotEmpty() || (chosen != portrait && chosen != variant &&
        (role != CompanionRole.NAIWA || outfit != Outfit()))
    return StageModel(chosen, fallback)
}

internal fun StageModel?.modelLabel(): String = when (this?.phase) {
    null -> "等待角色舞台"
    ModelPhase.LOADING -> "正在加载 ${asset.title}"
    ModelPhase.FAILED -> "模型加载失败"
    ModelPhase.READY -> buildString {
        if (fallback) append("已回退 · ")
        append(asset.title)
        if (asset == AvatarAsset.WHALE_PORTRAIT) {
            append(whale?.version?.let { " V$it" } ?: " · 版本未知")
        }
    }
}
