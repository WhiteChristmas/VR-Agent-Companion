package com.example.picospatialdemo.pa7f3c912.ui.voice.components

/** One glTF LINEAR sampler, with all weights for a key stored next to one another. */
internal class WhaleChannel(
    private val offset: Int,
    private val width: Int,
    private val times: FloatArray,
    private val values: FloatArray,
) {
    init {
        require(offset >= 0 && width > 0 && times.isNotEmpty() && values.size == times.size * width)
        require(times.indices.all { times[it].isFinite() && times[it] >= 0 && (it == 0 || times[it] > times[it - 1]) })
        require(values.all { it.isFinite() })
    }

    fun sample(seconds: Float, out: FloatArray) {
        // The PICO controller can seek backwards when a seated clip is interrupted.
        val hit = times.binarySearch(seconds)
        val right = (if (hit >= 0) hit else -hit - 1).coerceAtMost(times.lastIndex)
        val left = (right - 1).coerceAtLeast(0)
        val t = if (right == left) 0f else
            ((seconds - times[left]) / (times[right] - times[left])).coerceIn(0f, 1f)
        for (i in 0 until width) {
            val a = values[left * width + i]
            out[offset + i] = a + (values[right * width + i] - a) * t
        }
    }
}

/**
 * Shadow translation and scale occupy the first six floats. Each mesh then owns
 * a contiguous slice, in the authored target order, independent of SDK indices.
 */
internal class WhaleTracks(
    val meshes: Map<String, List<String>>,
    private val clips: Map<String, List<WhaleChannel>>,
    gripEnabled: Boolean = false,
) {
    val channelCount = clips.values.sumOf { it.size }
    private val rest = FloatArray(FIRST_WEIGHT + meshes.values.sumOf { it.size }).also {
        it.fill(1f, 3, FIRST_WEIGHT)
    }
    private val foldIndex = if (gripEnabled) meshes.values.flatten().indexOf("GreetingFold") else -1
    val greetingFold: Float get() = if (foldIndex < 0) 0f else frame[FIRST_WEIGHT + foldIndex]
    private val from = rest.copyOf()
    val frame = rest.copyOf()
    private var current = emptyList<WhaleChannel>()
    private var fade = 0f

    fun start(name: String, blendSeconds: Float) {
        frame.copyInto(from)
        current = clips[name].orEmpty()
        fade = blendSeconds
    }

    fun sample(seconds: Float) {
        rest.copyInto(frame)
        if (!seconds.isFinite()) return
        for (i in current.indices) current[i].sample(seconds, frame)
        if (fade > 0f) {
            val t = (seconds / fade).coerceIn(0f, 1f)
            if (t == 1f) {
                // A loop or reverse seek back to time zero must not restart the crossfade.
                fade = 0f
            } else {
                for (i in frame.indices) frame[i] = from[i] + (frame[i] - from[i]) * t
            }
        }
    }

    fun reset() {
        current = emptyList()
        fade = 0f
        rest.copyInto(frame)
    }

    companion object {
        const val FIRST_WEIGHT = 6
    }
}

/** The pinch spans the fifth and sixth springs. Preserve authored motion and direct input. */
internal fun greetingSpringScale(joint: String, fold: Float): Float {
    if (joint != "DS_skirt_5_02" && joint != "DS_skirt_6_02") return 1f
    if (!fold.isFinite() || fold <= .01f) return 1f
    val t = ((fold - .01f) / .38f).coerceAtMost(1f)
    return 1f - .9f * t * t * (3f - 2f * t)
}
