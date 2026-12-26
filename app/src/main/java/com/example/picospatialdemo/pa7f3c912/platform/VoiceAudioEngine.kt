package com.example.picospatialdemo.pa7f3c912.platform

import android.annotation.SuppressLint
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.os.Handler
import android.os.Looper
import android.media.audiofx.AcousticEchoCanceler
import kotlin.concurrent.thread
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * Handles 16 kHz mono PCM microphone capture and 24 kHz mono PCM playback
 * matching Gemini 4 Live audio requirements.
 */
class VoiceAudioEngine {
    private val playbackLock = Any()

    @Volatile
    private var capturing = false

    @Volatile
    private var muted = false

    private var recordThread: Thread? = null
    private var audioRecord: AudioRecord? = null
    private var echoCanceler: AcousticEchoCanceler? = null
    private val envelope = SpeechEnvelope()
    private val probe = PlaybackProbe()
    private val handler by lazy { Handler(Looper.getMainLooper()) }
    private val checkHead = object : Runnable {
        override fun run() {
            synchronized(probe) {
                val track = audioTrack ?: return
                val head = runCatching { track.playbackHeadPosition }.getOrNull() ?: return
                if (probe.poll(head, System.nanoTime())) handler.postDelayed(this, 10L)
            }
        }
    }

    fun speechLevel(): Float {
        val track = audioTrack ?: return 0f
        return runCatching { envelope.level(track.playbackHeadPosition) }.getOrDefault(0f)
    }

    @Volatile private var audioTrack: AudioTrack? = null
    private var needsFadeIn = true
    private var lastWriteElapsedNs = 0L
    private var carryByte: Byte? = null

    private var captureOnDemand: (() -> Unit)? = null

    @Synchronized
    fun setMuted(value: Boolean) {
        muted = value
        if (value) stopCapture() else if (!capturing) captureOnDemand?.invoke()
    }

    @SuppressLint("MissingPermission")
    @Synchronized
    fun start(audioInput: Boolean = true, onMicChunk: (ByteArray) -> Unit, onError: (String) -> Unit) {
        stop()
        initPlayback(onError)
        if (audioInput) {
            captureOnDemand = {
                if (!initCapture(onMicChunk, onError)) stopCapture()
            }
            if (!muted) captureOnDemand?.invoke()
        }
    }

    private fun initPlayback(onError: (String) -> Unit): Boolean {
        return try {
            val minBuffer = AudioTrack.getMinBufferSize(
                OUTPUT_SAMPLE_RATE,
                AudioFormat.CHANNEL_OUT_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
            ).coerceAtLeast(OUTPUT_SAMPLE_RATE / 2)

            val track = AudioTrack.Builder()
                .setAudioAttributes(
                    AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                        .build(),
                )
                .setAudioFormat(
                    AudioFormat.Builder()
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setSampleRate(OUTPUT_SAMPLE_RATE)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                        .build(),
                )
                .setTransferMode(AudioTrack.MODE_STREAM)
                .setBufferSizeInBytes(minBuffer * 2)
                .build()

            synchronized(playbackLock) {
                envelope.reset()
                audioTrack = track
                needsFadeIn = true
                lastWriteElapsedNs = 0L
                carryByte = null
            }
            true
        } catch (t: Throwable) {
            onError("Audio playback init failed: ${t.message}")
            false
        }
    }

    @SuppressLint("MissingPermission")
    private fun initCapture(onMicChunk: (ByteArray) -> Unit, onError: (String) -> Unit): Boolean {
        return try {
            val minBuffer = AudioRecord.getMinBufferSize(
                INPUT_SAMPLE_RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
            ).coerceAtLeast(CHUNK_BYTES * 2)

            val recorder = AudioRecord(
                MediaRecorder.AudioSource.VOICE_COMMUNICATION,
                INPUT_SAMPLE_RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                minBuffer * 2,
            )
            if (recorder.state != AudioRecord.STATE_INITIALIZED) {
                recorder.release()
                onError("AudioRecord failed to initialize (check RECORD_AUDIO permission).")
                return false
            }

            audioRecord = recorder
            if (AcousticEchoCanceler.isAvailable()) {
                echoCanceler = AcousticEchoCanceler.create(recorder.audioSessionId)?.apply {
                    enabled = true
                }
            }

            capturing = true
            recorder.startRecording()

            recordThread = thread(start = true, name = "pico-voice-mic") {
                val buffer = ByteArray(CHUNK_BYTES)
                var warmupRemaining = MIC_WARMUP_BYTES
                var fadeFirstChunk = true
                while (capturing && audioRecord === recorder) {
                    val read = recorder.read(buffer, 0, buffer.size)
                    if (!capturing || audioRecord !== recorder || read < 0) break
                    if (read > 0) {
                        if (warmupRemaining > 0) {
                            warmupRemaining -= read
                            continue
                        }
                        if (!muted) {
                            val chunk = buffer.copyOf(read)
                            if (fadeFirstChunk) {
                                fadeFirstChunk = false
                                onMicChunk(applyFadeInPcm16(chunk, INPUT_SAMPLE_RATE, FADE_IN_MS))
                            } else {
                                onMicChunk(chunk)
                            }
                        } else {
                            fadeFirstChunk = true
                        }
                    }
                }
            }
            true
        } catch (t: Throwable) {
            onError("Microphone init failed: ${t.message}")
            false
        }
    }

    internal fun playPcmChunk(
        pcm24kMono: ByteArray,
        receivedNs: Long,
        onStart: ((PlaybackStart) -> Unit)? = null,
    ) {
        if (pcm24kMono.isEmpty()) return
        synchronized(playbackLock) {
            val track = audioTrack ?: return
            if (onStart != null) probe.begin(receivedNs, onStart)
            val aligned = alignPcm16Locked(pcm24kMono)
            if (aligned.isEmpty()) return

            val nowNs = System.nanoTime()
            val isNewUtterance = needsFadeIn ||
                track.playState != AudioTrack.PLAYSTATE_PLAYING ||
                (lastWriteElapsedNs != 0L && nowNs - lastWriteElapsedNs > IDLE_GAP_NS)

            val payload = if (isNewUtterance) {
                track.setVolume(1f)
                // Prime the empty streaming buffer before starting the output device.
                if (!track.writeFully(LEAD_IN_SILENCE)) return
                if (track.playState != AudioTrack.PLAYSTATE_PLAYING) {
                    track.play()
                }
                needsFadeIn = false
                applyFadeInPcm16(aligned, OUTPUT_SAMPLE_RATE, FADE_IN_MS)
            } else {
                aligned
            }

            needsFadeIn = !track.writeFully(payload)
            lastWriteElapsedNs = System.nanoTime()
        }
    }

    private fun AudioTrack.writeFully(bytes: ByteArray): Boolean {
        var offset = 0
        while (offset < bytes.size) {
            val written = write(bytes, offset, minOf(960, bytes.size - offset), AudioTrack.WRITE_BLOCKING)
            if (written <= 0) return false
            if (probe.written(bytes, offset, written, System.nanoTime())) {
                handler.removeCallbacks(checkHead)
                handler.post(checkHead)
            }
            envelope.append(bytes, offset, written)
            offset += written
        }
        return true
    }

    fun clearPlayback() {
        synchronized(playbackLock) {
            val track = audioTrack ?: return
            fadeOutAndFlushLocked(track)
            needsFadeIn = true
            lastWriteElapsedNs = 0L
            carryByte = null
        }
    }

    @Synchronized
    fun stop() {
        captureOnDemand = null
        stopCapture()
        releasePlayback()
    }

    private fun stopCapture() {
        capturing = false
        runCatching { audioRecord?.stop() }
        recordThread?.join(300)
        recordThread = null

        runCatching { echoCanceler?.release() }
        echoCanceler = null

        runCatching { audioRecord?.release() }
        audioRecord = null
    }

    private fun releasePlayback() {
        synchronized(playbackLock) {
            val track = audioTrack
            if (track != null) {
                fadeOutAndFlushLocked(track)
                runCatching {
                    track.stop()
                    track.release()
                }
            }
            audioTrack = null
            needsFadeIn = true
            lastWriteElapsedNs = 0L
            carryByte = null
        }
    }

    private fun fadeOutAndFlushLocked(track: AudioTrack) {
        probe.reset()
        handler.removeCallbacks(checkHead)
        runCatching {
            if (track.playState == AudioTrack.PLAYSTATE_PLAYING) {
                track.setVolume(0f)
                Thread.sleep(FADE_OUT_WAIT_MS)
                track.pause()
            }
            track.flush()
            envelope.reset()
        }
    }

    private fun alignPcm16Locked(input: ByteArray): ByteArray {
        val prev = carryByte
        val combined = if (prev != null) {
            carryByte = null
            ByteArray(input.size + 1).apply {
                this[0] = prev
                System.arraycopy(input, 0, this, 1, input.size)
            }
        } else {
            input
        }
        if (combined.size % 2 == 1) {
            carryByte = combined[combined.lastIndex]
            return combined.copyOf(combined.size - 1)
        }
        return combined
    }

    companion object {
        private const val INPUT_SAMPLE_RATE = 16000
        private const val OUTPUT_SAMPLE_RATE = 24000
        private const val CHUNK_BYTES = 3200 // 100 ms of 16 kHz 16-bit LE mono PCM
        private const val MIC_WARMUP_BYTES = CHUNK_BYTES // discard first 100 ms mic bias pop
        private const val FADE_IN_MS = 15
        private const val FADE_OUT_WAIT_MS = 20L
        private const val IDLE_GAP_NS = 250_000_000L
        private val LEAD_IN_SILENCE = ByteArray((OUTPUT_SAMPLE_RATE * 15 / 1000) * 2)

        internal fun applyFadeInPcm16(
            pcm: ByteArray,
            sampleRate: Int = OUTPUT_SAMPLE_RATE,
            fadeMs: Int = FADE_IN_MS,
        ): ByteArray {
            val sampleCount = pcm.size / 2
            val fadeSamples = min(sampleRate * fadeMs / 1000, sampleCount)
            if (fadeSamples <= 1) return pcm
            val out = pcm.copyOf()
            val denom = (fadeSamples - 1).toDouble()
            for (i in 0 until fadeSamples) {
                val lo = out[i * 2].toInt() and 0xFF
                val hi = out[i * 2 + 1].toInt()
                val sample = (hi shl 8) or lo
                val gain = 0.5 * (1.0 - cos(PI * i / denom))
                val scaled = (sample * gain).roundToInt().coerceIn(Short.MIN_VALUE.toInt(), Short.MAX_VALUE.toInt())
                out[i * 2] = (scaled and 0xFF).toByte()
                out[i * 2 + 1] = ((scaled shr 8) and 0xFF).toByte()
            }
            return out
        }
    }
}
