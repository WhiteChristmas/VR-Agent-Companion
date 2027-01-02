package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import android.util.Log
import com.example.picospatialdemo.pa7f3c912.BuildConfig
import com.example.picospatialdemo.pa7f3c912.ui.voice.PetMove
import com.example.picospatialdemo.pa7f3c912.ui.voice.IdleStyle
import com.example.picospatialdemo.pa7f3c912.ui.voice.Feeling
import com.example.picospatialdemo.pa7f3c912.ui.voice.restRoutine
import com.example.picospatialdemo.pa7f3c912.ui.voice.CompanionRole
import com.example.picospatialdemo.pa7f3c912.ui.voice.reaction
import androidx.compose.runtime.remember
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.Composable
import kotlinx.coroutines.flow.StateFlow
import androidx.compose.runtime.withFrameNanos
import com.pico.spatial.core.ecs.Entity
import com.pico.spatial.core.ecs.animation.AnimationPlayConfig
import com.pico.spatial.core.ecs.animation.AnimationPlaybackController
import com.pico.spatial.core.ecs.animation.AnimationTransitionMode
import com.pico.spatial.core.ecs.resource.AnimationResource
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.delay

internal interface RigPlayer {
    fun getAnimationResources(): List<AnimationResource>
    fun playAnimation(clip: AnimationResource, config: AnimationPlayConfig): AnimationPlaybackController?
}

internal fun Entity.asRigPlayer(): RigPlayer = object : RigPlayer {
    override fun getAnimationResources(): List<AnimationResource> =
        this@asRigPlayer.getAnimationResources().toList()

    override fun playAnimation(clip: AnimationResource, config: AnimationPlayConfig): AnimationPlaybackController =
        this@asRigPlayer.playAnimation(clip, config)
}

internal val CONTROL_CLIPS = setOf("jawLevel", "blinkLevel", "gazeLevel", "gazePitch", "decor")

internal fun stateClip(act: Act, clips: Set<String>): String =
    act.name.lowercase().takeIf { it in clips } ?: "idle"

internal fun bodyBlendSeconds(role: CompanionRole, act: Act, from: String?, to: String): Float = when {
    act == Act.GAGA -> .045f
    role == CompanionRole.WHALE && from == "wave" && to == "listen" -> .30f
    else -> .14f
}

internal fun attentionCycle(act: Act, clips: Set<String>): List<Pair<String, Long>> {
    val moves = when (act) {
        Act.LISTEN -> listOf(PetMove.listen, PetMove.nod, PetMove.listen)
        Act.THINK -> listOf(PetMove.think, PetMove.puzzle, PetMove.think)
        Act.WORK -> listOf(PetMove.work, PetMove.think, PetMove.work, PetMove.peek)
        else -> emptyList()
    }
    val cycle = moves.filter { it.name in clips }.map { it.name to it.ms }
    if (act == Act.WORK && "report" in clips) return cycle + ("report" to 2400L)
    return cycle
        .ifEmpty { listOf("idle" to 5200L) }
}

private data class BodyRequest(
    val act: Act, val action: String?, val step: Long, val idle: IdleStyle?, val pending: Long?,
)

// Match desktop/whaleBehavior.mjs. The seated hold still moves the tail, hair and
// cloth. Follow the nearer standing endpoint without skipping any time range.
// [seconds from upright, playback speed] slows the wrist turn, then eases
// the shoulders into standing.
private const val HOLD_SPEED = 40f
// V46 spreads the steep tail lift across both sides of the wrist turn.
private val exitPhases = listOf(
    2.5f to HOLD_SPEED, 2.2f to 32.5f, 2.08f to 13.2f, 2f to 7.1f, 1.84f to 5.08f, 1.66f to 6.09f, 1.42f to 6.11f,
    1.25f to 8.4f, .98f to 9.1f, .78f to 8.7f, .5f to 8.24f, .36f to 19f, 0f to 36f,
)

internal fun seatExitSeconds(at: Float, elapsed: Float): Float {
    var distance = minOf(at, 10f - at).coerceAtLeast(0f)
    // A cubic velocity ramp loses 3/4 of its duration. Spend skipped hold
    // time on a softer start, then rejoin the same arc by 134 ms.
    val delay = minOf(.06f + .06f * maxOf(0f, distance - 2f), 2f / 75f + (5f - distance) / HOLD_SPEED)
    val ramp = 4f * delay / 3f
    val t = elapsed.coerceAtLeast(0f)
    var left = if (t < ramp) t * t * t * t / (4f * ramp * ramp * ramp) else t - delay
    for ((edge, speed) in exitPhases) {
        if (distance <= edge) continue
        val span = (distance - edge) / speed
        if (left < span) {
            distance -= left * speed
            break
        }
        distance = edge
        left -= span
    }
    return if (at < 5f) distance else 10f - distance
}

@Composable
internal fun PlayPet(display: StateFlow<Boolean>, player: RigPlayer, modelKey: Any, role: CompanionRole, act: Act, action: String?, step: Long, style: IdleStyle,
                     onPlaying: (String?) -> Unit, feeling: Feeling, reactionId: Long, speechLevel: () -> Float,
                     meshPlayback: WhaleMeshPlayback? = null,
                     nativeFace: Boolean = false, blinkLevel: () -> Float = { 0f }, gazeX: () -> Float = { 0f },
                     gazeY: () -> Float = { 0f }, fallback: () -> Unit) {
    val idle = style.takeIf { act == Act.IDLE && action == null }
    val currentFeeling = rememberUpdatedState(feeling)
    val currentStyle = rememberUpdatedState(style)
    val library = remember(modelKey, role) { WhaleMotionLibrary() }
    val report = rememberUpdatedState(onPlaying)
    var bodyClip by remember(modelKey) { mutableStateOf<String?>(null) }
    val lastClip = remember(modelKey, role) { arrayOfNulls<String>(1) }
    fun playing(name: String?) {
        if (name != null || !display.value) lastClip[0] = name
        bodyClip = name
        report.value(name)
    }
    val rounds = remember(modelKey, role) { intArrayOf(0) }
    val lastIdleReaction = remember(modelKey, role) { longArrayOf(-1L) }
    val lastReaction = remember(modelKey) { longArrayOf(-1L) }
    val pending = reactionId.takeIf { idle != null }
    // A display wake restarts the controller, not the spoken turn's greeting.
    val introPlayed = remember(modelKey, act, action, step, pending) { booleanArrayOf(false) }
    val request = BodyRequest(act, action, step, idle, pending)
    val latestRequest = rememberUpdatedState(request)
    var seated by remember(modelKey, role) { mutableStateOf<BodyRequest?>(null) }
    MotionEffect(display, modelKey, role, seated ?: request) {
        try {
            val clips = player.getAnimationResources().associateBy { it.getName() }
            check("idle" in clips) { "Missing idle clip: ${clips.keys}" }
            if (role == CompanionRole.WHALE && "tailGreeting" in clips && act.whaleAttending) {
                // On wake, listen first. A previous answer's greeting cannot
                // become an idle follow-up after a short interruption.
                library.resume()
                lastIdleReaction[0] = lastReaction[0]
            }
            fun playBody(name: String): AnimationPlaybackController {
                val fade = bodyBlendSeconds(role, act, lastClip[0], name)
                val config = AnimationPlayConfig(
                    transitionDuration = fade,
                    transitionMode = AnimationTransitionMode.CROSSFADE,
                )
                val controller = checkNotNull(player.playAnimation(clips.getValue(name), config))
                if (!controller.valid) {
                    controller.close()
                    error("Invalid playback controller for $name")
                }
                meshPlayback?.start(name, controller, fade)
                return controller
            }
            val resting = idle != null
            val automatic = if (lastReaction[0] == reactionId) Feeling.CALM else currentFeeling.value
            val intro = reaction(automatic, style, action, act == Act.TALK, resting)
            if (resting && intro != null) delay(350) // let an incoming speech turn take priority
            if (resting || act == Act.TALK) lastReaction[0] = reactionId
            if (!introPlayed[0] && (resting || act == Act.TALK) && intro != null && intro.name in clips) {
                val controller = playBody(intro.name)
                try {
                    playing(intro.name)
                    introPlayed[0] = true
                    Log.i("NaiwaRig", "Reaction ${intro.name}")
                    delay(intro.ms)
                } finally {
                    meshPlayback?.stop(controller)
                    controller.close()
                }
            }
            val sequence = when {
                act == Act.TALK -> listOf(PetMove.talk, PetMove.chat, PetMove.explain)
                    .filter { it.name in clips }.map { it.name to it.ms }.ifEmpty { listOf("idle" to 7200L) }
                action != null && action !in CONTROL_CLIPS && action in clips -> listOf(action to 0L)
                act == Act.IDLE -> null
                act in setOf(Act.LISTEN, Act.THINK, Act.WORK) -> attentionCycle(act, clips.keys)
                else -> listOf(stateClip(act, clips.keys) to 0L)
            }
            val started = System.nanoTime()
            while (true) {
                val elapsedMs = (System.nanoTime() - started) / 1_000_000L
                // A speaking turn may carry an explicit one-shot greeting, already played above.
                val selected = if (role == CompanionRole.WHALE && "tailGreeting" in clips &&
                    (action == null || act == Act.TALK))
                    library.next(act, currentFeeling.value, currentStyle.value, clips.keys) else null
                val cycle = selected?.let { listOf(it) } ?: sequence ?: role.restRoutine(
                    style, currentFeeling.value, elapsedMs, rounds[0]++, clips.keys,
                    newReaction = lastIdleReaction[0] != reactionId,
                ).also { lastIdleReaction[0] = reactionId }
                for ((name, duration) in cycle) {
                    val controller = playBody(name)
                    try {
                        playing(name)
                        Log.i("NaiwaRig", "Playing $name (${clips.size} clips)")
                        if (name == "sitSeiza" && duration == 10000L) {
                            seated = request
                            try {
                                val start = System.nanoTime()
                                while (latestRequest.value == request && System.nanoTime() - start < 10_000_000_000L) {
                                    delay(16)
                                }
                                if (latestRequest.value != request) {
                                    controller.pause()
                                    val exit = System.nanoTime()
                                    val at = if (meshPlayback != null) controller.getTime().coerceIn(0f, 10f)
                                        else (exit - start) / 1e9f
                                    do {
                                        withFrameNanos { }
                                        val time = seatExitSeconds(at, (System.nanoTime() - exit) / 1e9f)
                                        controller.setTime(time)
                                    } while (time > 0f && time < 10f)
                                }
                            } finally {
                                seated = null
                            }
                            if (latestRequest.value != request) return@MotionEffect
                        } else if (duration == 0L) awaitCancellation() else delay(duration)
                    } finally {
                        meshPlayback?.stop(controller)
                        controller.close()
                    }
                }
            }
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (failure: Exception) {
            Log.w("NaiwaRig", "Using static fallback", failure)
            fallback()
        } finally {
            playing(null)
        }
    }

    // Keep authored speech on older rigs and players without layered animation.
    if (act == Act.TALK && !nativeFace) MotionEffect(display, modelKey) {
        try {
            val jaw = player.getAnimationResources().firstOrNull { it.getName() == "jawLevel" }
                ?: return@MotionEffect
            val layer = player.playAnimation(jaw, AnimationPlayConfig(
                transitionDuration = 0f, blendLayer = 1, blendWeight = 1f,
            )) ?: return@MotionEffect
            try {
                layer.pause()
                val motion = JawMotion()
                var started = false
                var settled = false
                while (true) {
                    val now = withFrameNanos { it }
                    val level = motion.sample(now, speechLevel()) ?: continue
                    layer.setTime(level)
                    if (BuildConfig.DEBUG && !started && level > 0f) {
                        started = true
                        Log.i("NaiwaRig", "Jaw layer active")
                    } else if (BuildConfig.DEBUG && started && !settled && level == 0f) {
                        settled = true
                        Log.i("NaiwaRig", "Jaw layer at rest")
                    }
                }
            } finally {
                // Release on the closed pose even if barge-in cancels the frame loop.
                runCatching { layer.setTime(0f) }
                layer.close()
            }
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (failure: Exception) {
            Log.w("NaiwaRig", "Using authored mouth motion", failure)
        }
    }

    // Layered blink (blendLayer 2) for rigs that export blinkLevel.
    if (!nativeFace && !suppressBlink(act, action ?: bodyClip)) MotionEffect(display, modelKey) {
        try {
            val blinkClip = player.getAnimationResources().firstOrNull { it.getName() == "blinkLevel" }
                ?: return@MotionEffect
            val layer = player.playAnimation(blinkClip, AnimationPlayConfig(
                transitionDuration = 0f, blendLayer = 2, blendWeight = 1f,
            )) ?: return@MotionEffect
            try {
                layer.pause()
                var started = false
                while (true) {
                    withFrameNanos { }
                    val level = blinkLevel().coerceIn(0f, 1f)
                    layer.setTime(level)
                    if (BuildConfig.DEBUG && !started && level > 0.2f) {
                        started = true
                        Log.i("NaiwaRig", "Blink layer active")
                    }
                }
            } finally {
                runCatching { layer.setTime(0f) }
                layer.close()
            }
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (failure: Exception) {
            Log.w("NaiwaRig", "Using authored blink motion", failure)
        }
    }

    val whaleFace = role == CompanionRole.WHALE && nativeFace
    if (!suppressGaze(act, gazeAction(act, action, bodyClip, whaleFace), whaleFace)) {
        GazeLayer(display, player, modelKey, "gazeLevel", 3, gazeX)
        // Use blendLayer 4 so vertical gaze never collides with blinkLevel (blendLayer 2).
        GazeLayer(display, player, modelKey, "gazePitch", 4, gazeY)
    }
}

@Composable
private fun GazeLayer(display: StateFlow<Boolean>, player: RigPlayer, modelKey: Any,
                      clipName: String, slot: Int, position: () -> Float) {
    val current = rememberUpdatedState(position)
    MotionEffect(display, modelKey, clipName) {
        try {
            val resources = player.getAnimationResources()
            val clip = resources.firstOrNull { it.getName() == clipName } ?: return@MotionEffect
            val layer = player.playAnimation(clip, AnimationPlayConfig(
                transitionDuration = 0f, blendLayer = slot, blendWeight = 1f,
            )) ?: return@MotionEffect
            try {
                layer.pause()
                layer.setTime(.5f)
                var last = .5f
                var started = false
                while (true) {
                    withFrameNanos { }
                    val t = (current.value().coerceIn(-1f, 1f) + 1f) * .5f
                    if (t == last) continue
                    layer.setTime(t)
                    last = t
                    if (BuildConfig.DEBUG && !started && kotlin.math.abs(t - .5f) > .05f) {
                        started = true
                        Log.i("NaiwaRig", "Gaze layer active: $clipName")
                    }
                }
            } finally {
                runCatching { layer.setTime(.5f) }
                layer.close()
            }
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (failure: Exception) {
            Log.w("NaiwaRig", "Using authored gaze motion", failure)
        }
    }
}
