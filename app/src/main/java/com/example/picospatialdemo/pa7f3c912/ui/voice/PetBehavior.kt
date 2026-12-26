package com.example.picospatialdemo.pa7f3c912.ui.voice

/** Local, short-lived reactions. Never retain transcripts or infer a long-term user profile. */
enum class Feeling(val label: String, val response: PetMove?) {
    CALM("自在", null),
    BASHFUL("有点害羞", PetMove.shy),
    CARING("想抱抱你", PetMove.hug),
    DELIGHTED("开心", PetMove.cheer),
    RELIEVED("有成就感", PetMove.proud),
    PUZZLED("有点困惑", PetMove.puzzle);

    companion object {
        fun fromSpeech(text: String): Feeling {
            val cue = text.trim().removePrefix(VoiceUiState.DEFAULT_CHARACTER).trim('，', '。', ' ', '！', '!', '~', '～', ',')
            return when {
                cue in listOf("真棒", "你真棒", "你好可爱", "你真可爱", "好可爱", "你太厉害了", "夸夸你") -> BASHFUL
                cue in listOf("我好累", "我今天好累", "我有点难过", "我好难过", "今天好累", "我不开心") -> CARING
                cue in listOf("我成功了", "我做到了", "我好开心", "太好了", "终于搞定了") -> DELIGHTED
                else -> CALM
            }
        }
    }
}

/** Choose one non-repeating move for animated avatars; return null for static ones. */
internal fun chooseNonRepeatingMove(
    candidates: List<PetMove>,
    recent: List<PetMove>,
    hasMotion: Boolean = true,
): PetMove? {
    if (!hasMotion || candidates.isEmpty()) return null
    return candidates.firstOrNull { it !in recent }
        ?: recent.firstOrNull { it in candidates }
        ?: candidates.first()
}

/** Choose one body gesture. The audio layer independently drives the jaw. */
internal fun reaction(
    feeling: Feeling, style: IdleStyle, requested: String?, speaking: Boolean, resting: Boolean,
): PetMove? = when {
    requested != null -> PetMove.entries.find { it.name == requested }
    style == IdleStyle.QUIET || (!speaking && !resting) -> null
    else -> feeling.response
}

/** Resolve one rest cycle at a time so long pauses don't require a polling job. */
internal fun idleCycle(style: IdleStyle, feeling: Feeling, elapsedMs: Long): List<Pair<String, Long>> {
    val breath = "idle" to 7200L
    fun PetMove.clip() = name to ms
    return when {
        style == IdleStyle.QUIET -> listOf(breath)
        feeling == Feeling.CARING -> listOf(breath, PetMove.nod.clip(), breath, PetMove.listen.clip())
        feeling == Feeling.PUZZLED -> listOf(breath, PetMove.think.clip(), breath)
        elapsedMs >= 360_000 -> listOf(breath, breath, PetMove.sleep.clip(), breath, PetMove.stretch.clip())
        elapsedMs >= 120_000 -> listOf(breath, PetMove.peek.clip(), breath, PetMove.rub.clip(),
            breath, if (style == IdleStyle.PLAYFUL) PetMove.wave.clip() else PetMove.wink.clip())
        feeling == Feeling.DELIGHTED || feeling == Feeling.RELIEVED -> IdleStyle.PLAYFUL.cycle()
        else -> style.cycle()
    }
}
