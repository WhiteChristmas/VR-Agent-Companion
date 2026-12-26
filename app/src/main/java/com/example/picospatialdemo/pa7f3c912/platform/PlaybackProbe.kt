package com.example.picospatialdemo.pa7f3c912.platform

/** Offsets from the first received PCM chunk, using one headset clock. */
internal data class PlaybackStart(val writeMs: Long, val playbackMs: Long)

/** Count only frames accepted by the track, including its silent primer. */
internal class PlaybackProbe(private var frames: Long = 0) {
    private var receivedNs = 0L
    private var callback: ((PlaybackStart) -> Unit)? = null
    private var target: Long? = null
    private var writtenNs = 0L

    @Synchronized fun begin(nowNs: Long, onStart: (PlaybackStart) -> Unit) {
        receivedNs = nowNs
        callback = onStart
        target = null
    }

    @Synchronized fun reset() {
        frames = 0
        target = null
        callback = null
    }

    /** Return true only when a new target needs polling. PCM is mono signed LE16. */
    @Synchronized fun written(bytes: ByteArray, offset: Int, size: Int, nowNs: Long): Boolean {
        val base = frames
        frames += size / 2
        if (callback == null || target != null) return false
        for (i in offset until offset + size - 1 step 2) {
            val sample = (bytes[i].toInt() and 255) or (bytes[i + 1].toInt() shl 8)
            if (sample !in -180..180) {
                target = (base + (i - offset) / 2 + 1) and 0xffffffffL
                writtenNs = nowNs
                return true
            }
        }
        return false
    }

    /** The playback head is an unsigned 32-bit frame counter. */
    @Synchronized fun poll(head: Int, nowNs: Long): Boolean {
        val frame = target ?: return false
        val elapsed = nowNs - receivedNs
        if (elapsed in 0..30_000_000_000L) {
            if (((head.toLong() - frame) and 0xffffffffL) >= 0x80000000L) return true
        }
        val deliver = callback
        callback = null
        target = null
        if (elapsed in 0..30_000_000_000L && nowNs >= writtenNs) {
            deliver?.invoke(PlaybackStart((writtenNs - receivedNs) / 1_000_000L, elapsed / 1_000_000L))
        }
        return false
    }
}
