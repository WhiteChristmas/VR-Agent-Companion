package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import com.example.picospatialdemo.pa7f3c912.platform.Vowel
import android.media.MediaPlayer
import com.example.picospatialdemo.pa7f3c912.BuildConfig
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.runtime.withFrameNanos
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import com.example.picospatialdemo.pa7f3c912.ui.voice.PetMove
import com.example.picospatialdemo.pa7f3c912.ui.voice.tapResponses
import com.example.picospatialdemo.pa7f3c912.ui.voice.landingMove
import com.example.picospatialdemo.pa7f3c912.ui.voice.IdleStyle
import com.pico.spatial.ui.platform.LocalVolumeViewPointManager
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.offset as offsetXY
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.domain.model.PetMood
import com.example.picospatialdemo.pa7f3c912.ui.voice.StageDimensions
import com.example.picospatialdemo.pa7f3c912.ui.voice.AvatarAsset
import com.example.picospatialdemo.pa7f3c912.ui.voice.ModelPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.StageModel
import com.example.picospatialdemo.pa7f3c912.ui.voice.selectStageModel
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceUiState
import com.example.picospatialdemo.pa7f3c912.ui.voice.resolveStageDimensions
import kotlin.math.roundToInt
import com.pico.spatial.ui.design.Button
import com.pico.spatial.ui.design.ButtonDefaults
import com.pico.spatial.ui.design.CircularProgressIndicator
import com.pico.spatial.ui.design.PicoTheme
import com.pico.spatial.ui.design.Text
import com.pico.spatial.core.ecs.BlendShapeControllerComponent
import com.pico.spatial.core.ecs.Entity
import com.pico.spatial.core.ecs.LookAtComponent
import com.pico.spatial.core.ecs.LookAtForwardDirection
import com.pico.spatial.core.ecs.ModelComponent
import com.pico.spatial.core.ecs.SkeletonPoseComponent
import com.pico.spatial.core.ecs.TransformComponent
import com.pico.spatial.core.ecs.event.AnimationEvents
import com.pico.spatial.core.lifecycle.Cancellable
import com.pico.spatial.core.math.EulerAngles
import com.pico.spatial.core.math.Quat
import com.pico.spatial.core.math.Vector3
import com.pico.spatial.ui.foundation.content.SpatialView
import com.pico.spatial.ui.foundation.effect3d.rotate3D
import com.pico.spatial.ui.foundation.geometry.RotationAxis3D
import com.pico.spatial.ui.foundation.layout.depth
import com.pico.spatial.ui.foundation.layout.offset
import com.pico.spatial.ui.foundation.material.backgroundMaterial
import com.pico.spatial.ui.platform.LengthUnit
import com.pico.spatial.ui.platform.LocalPhysicalLengthConverter
import com.pico.spatial.ui.platform.Material
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlin.math.abs

internal fun availableGestures(clips: Set<String>): Set<String> =
    if ("idle" in clips) PetMove.entries.map { it.name }.filterTo(mutableSetOf()) { it in clips }
    else emptySet()

@Composable
fun MascotStage(
    state: VoiceUiState,
    speechLevel: () -> Float,
    vowel: () -> Vowel,
    onMotion: (Set<String>) -> Unit,
    onModel: (StageModel?) -> Unit,
    onStopPreview: () -> Unit,
    onViewpoint: (String) -> Unit,
    onReact: (PetMove) -> Unit,
    onOfflineTap: () -> Unit,
    onSignature: () -> Unit,
    onCycleSize: () -> Unit,
    onStartListening: () -> Unit,
    onTogglePanel: () -> Unit,
    onExitApp: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val direction by LocalVolumeViewPointManager.current.viewpoint
    LaunchedEffect(direction) {
        onViewpoint(when (direction.name) {
            "Back" -> "背面"
            "Right" -> "右侧"
            "Left" -> "左侧"
            else -> "正面"
        })
    }
    val assets = LocalContext.current.assets
    val files = remember(assets) { assets.list("").orEmpty().toSet() }
    var failed by remember(state.role, state.outfit) { mutableStateOf(emptySet<AvatarAsset>()) }
    val selection = remember(files, state.role, state.outfit, failed) {
        selectStageModel(state.role, state.outfit, files, failed)
    }
    val avatar = selection.asset.file
    val online = state.voiceActive
    val clips = remember(files, state.role) { if (state.role.id != "naiwa") emptyList() else listOf("naiwa-gaga.wav", "nailong-laugh.mp3").filter { it in files } }
    val responses = remember(state.role) { state.role.tapResponses() }
    val canPerform = state.canPreview && (online || clips.isNotEmpty() || responses.isNotEmpty())
    var nextClip by remember { mutableStateOf(0) }
    var playing by remember(state.role, canPerform, online, state.preview != null) { mutableStateOf<String?>(null) }
    // The bridge owns speech when its microphone is live. A second local
    // player would feed its own voice into the recognizer.
    val offlineCue = state.preview?.move?.name == "gaga" && !online && "naiwa-gaga.wav" in clips
    val clip = if (offlineCue) "naiwa-gaga.wav" else playing
    if (clip != null) {
        DisposableEffect(assets, clip, state.preview?.serial) {
            val player = MediaPlayer()
            runCatching {
                assets.openFd(clip).use { fd ->
                    player.setDataSource(fd.fileDescriptor, fd.startOffset, fd.length)
                }
                player.setOnPreparedListener { it.start() }
                player.setOnCompletionListener { playing = null }
                player.setOnErrorListener { _, _, _ -> playing = null; true }
                player.prepareAsync()
            }.onFailure { playing = null }
            onDispose { player.release() }
        }
        if (!offlineCue) LaunchedEffect(clip) {
            delay(2400)
            playing = null
        }
    }

    val isPortraitAvatar = avatar.endsWith("-portrait.glb")
    val converter = LocalPhysicalLengthConverter.current
    val dpPerMeter = remember(converter) {
        val m = converter.dpToLength(1000.dp, LengthUnit.Meters)
        if (m.isFinite() && m > 0.05f) 1000f / m else 1250f
    }
    val dims = resolveStageDimensions(
        heightMeters = state.characterHeightM,
        isPortrait = isPortraitAvatar,
        isWhale = avatar == "whale-portrait.glb",
        dpPerMeter = dpPerMeter,
    )
    val hudZ = dims.hudZDp.dp

    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(horizontal = 16.dp, vertical = 10.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        MascotSubtitleArea(
            state = state,
            clip = clip,
            hudZ = hudZ,
            modifier = Modifier
                .fillMaxWidth()
                .height(108.dp),
        )

        MascotModelViewport(
            state = state,
            dims = dims,
            dpPerMeter = dpPerMeter,
            onMotion = onMotion,
            selection = selection,
            onModel = onModel,
            onRigError = {
                onMotion(emptySet())
                failed = failed + selection.asset
            },
            onReact = onReact,
            canPerform = canPerform || state.preview != null,
            onStopPreview = onStopPreview,
            speechLevel = speechLevel,
            vowel = vowel,
            clip = clip,
            onTap = {
                when {
                    state.preview != null -> onStopPreview()
                    online -> onSignature()
                    responses.isNotEmpty() -> onOfflineTap()
                    playing != null -> playing = null
                    else -> {
                        playing = clips[nextClip]
                        nextClip = (nextClip + 1) % clips.size
                    }
                }
            },
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
                // Keep the same model height while clearing the whale's animated fringe.
                .padding(
                    top = if (avatar == "whale-portrait.glb") 24.dp else 0.dp,
                    bottom = when {
                        avatar == "whale-portrait.glb" -> 32.dp
                        isPortraitAvatar -> 56.dp
                        else -> 0.dp
                    },
                ),
        )

        MascotDock(
            state = state,
            dims = dims,
            onCycleSize = onCycleSize,
            onStartListening = onStartListening,
            onTogglePanel = onTogglePanel,
            onExitApp = onExitApp,
        )
    }
}

@Composable
private fun MascotSubtitleArea(
    state: VoiceUiState,
    clip: String?,
    hudZ: androidx.compose.ui.unit.Dp,
    modifier: Modifier = Modifier,
) {
    val colors = PicoTheme.colorScheme
    val subtitleText = when {
        clip == "naiwa-gaga.wav" || (state.role.id == "naiwa" && state.action == "gaga") -> "嘎嘎滴辣虾！"
        else -> resolveMascotSubtitle(state, clip != null)
    }
    val badgeLabel = resolveMascotBadge(state, clip != null)
    val dotColor = when {
        state.phase == ConnectionPhase.ERROR || state.mood == PetMood.ERROR -> colors.error
        state.phase == ConnectionPhase.CONNECTING || state.phase == ConnectionPhase.PAIRING ||
            state.phase == ConnectionPhase.VOICE_ERROR -> colors.alert
        state.mood == PetMood.SPEAKING || state.mood == PetMood.LISTENING || state.pcConnected -> colors.interaction
        else -> colors.labelSecondary
    }
    val scrollState = rememberScrollState()
    LaunchedEffect(subtitleText) {
        if (subtitleText.isNotEmpty()) {
            scrollState.animateScrollTo(scrollState.maxValue)
        }
    }

    Box(
        modifier = modifier,
        contentAlignment = Alignment.BottomCenter,
    ) {
        AnimatedVisibility(
            visible = subtitleText.isNotBlank(),
            enter = fadeIn(tween(180)),
            exit = fadeOut(tween(180)),
        ) {
            val shape = RoundedCornerShape(22.dp)
            Column(
                modifier = Modifier
                    .offset(z = hudZ)
                    .widthIn(min = 160.dp, max = 460.dp)
                    .heightIn(max = 104.dp)
                    .clip(shape)
                    .backgroundMaterial(enable = true, style = Material.Regular)
                    .background(colors.fillTertiary.copy(alpha = 0.25f), shape)
                    .border(1.dp, colors.dividerLine, shape)
                    .padding(horizontal = 16.dp, vertical = 10.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Box(Modifier.size(7.dp).background(dotColor, CircleShape))
                    Text(
                        text = badgeLabel,
                        style = PicoTheme.typography.labelSmall,
                        color = colors.labelSecondary,
                    )
                }
                Column(modifier = Modifier.verticalScroll(scrollState)) {
                    Text(
                        text = subtitleText,
                        style = PicoTheme.typography.bodyLargeMultiline,
                        color = colors.labelPrimary,
                    )
                }
            }
        }
    }
}

// Overlay cloth after the authored animation. Some SDK frames still contain
// our previous write. Never use that as the next base rotation.
private class HemJoint(
    val name: String,
    val pitch: Float,
    val liftRoll: Float,
    val sideDir: Int,
    val sideRoll: Float,
    val worldRest: Quat? = null,
) {
    private val states = mutableMapOf<SkeletonPoseComponent, Pair<Quat, Quat>>()

    fun updateAll(poses: List<Pair<Entity, SkeletonPoseComponent>>, pull: HemPull) {
        if (states.isEmpty() && pull.lift == 0f && pull.side == 0f) return
        // Read every skeleton before writing so shared native buffers never compound rotations.
        val snapshots = poses.mapNotNull { (_, skel) ->
            val raw = skel.getJointTransform(name)?.quaternion ?: return@mapNotNull null
            val prev = states[skel]
            val retained = prev != null && abs(raw.x * prev.first.x + raw.y * prev.first.y +
                raw.z * prev.first.z + raw.w * prev.first.w) > .9999999f
            Triple(skel, if (retained) prev.second else raw, retained)
        }
        if (pull.lift == 0f && pull.side == 0f) {
            for ((skel, authored, retained) in snapshots) {
                if (retained) skel.setJointRotation(name, authored)
            }
            states.clear()
            return
        }
        val roll = if (sideDir == 0) {
            sideRoll * pull.side
        } else {
            sideDir * (liftRoll * pull.lift + sideRoll * maxOf(0f, sideDir * pull.side))
        }
        val worldDelta = EulerAngles(pitch = -pitch * pull.lift, yaw = 0f, roll = roll).toQuat()
        val delta = if (worldRest != null) {
            val inv = Quat(-worldRest.x, -worldRest.y, -worldRest.z, worldRest.w)
            inv * worldDelta * worldRest
        } else worldDelta
        for ((skel, authored, _) in snapshots) {
            val result = authored * delta
            if (skel.setJointRotation(name, result)) {
                states[skel] = result to authored
            }
        }
    }
}

private fun collectEntities(root: Entity, out: MutableList<Entity>) {
    out.add(root)
    for (child in root.getChildren()) collectEntities(child, out)
}

private data class SkeletonBinding(
    val animTarget: Entity?,
    val skinnedMesh: Entity?,
    val skeletonPoses: List<Pair<Entity, SkeletonPoseComponent>>,
    val headJoint: String?,
    val headFlippedY: Boolean,
    val clips: Set<String>,
)

private fun bindModelSkeleton(loadedModel: Entity, needClips: Boolean): SkeletonBinding {
    val skinnedMeshes = loadedModel.findSkinnedMeshEntity()
    val skeletonPoses = mutableListOf<Pair<Entity, SkeletonPoseComponent>>()
    var headJoint: String? = null
    for (mesh in skinnedMeshes) {
        val candidate = SkeletonPoseComponent()
        mesh.components.set(candidate)
        if (candidate.getJointCount() > 0) {
            skeletonPoses.add(mesh to candidate)
            if (headJoint == null) headJoint = findHeadJointName(candidate.getJointNames())
        } else {
            mesh.components.remove(SkeletonPoseComponent::class.java)
        }
    }
    val animTarget = loadedModel.findSkeletonRootEntity().singleOrNull()
        ?: skinnedMeshes.firstOrNull()
    val skinnedMesh = skinnedMeshes.firstOrNull()
    val initHeadQ = headJoint?.let { j ->
        skeletonPoses.firstNotNullOfOrNull { (_, p) -> p.getJointTransform(j)?.quaternion }
    }
    val headFlippedY = initHeadQ != null && abs(initHeadQ.y) > 0.7f
    val clips = if (needClips) {
        runCatching {
            animTarget?.getAnimationResources()?.map { it.getName() }?.toSet().orEmpty()
        }.getOrDefault(emptySet())
    } else emptySet()
    return SkeletonBinding(
        animTarget = animTarget,
        skinnedMesh = skinnedMesh,
        skeletonPoses = skeletonPoses,
        headJoint = headJoint,
        headFlippedY = headFlippedY,
        clips = clips,
    )
}

private fun countPortraitHemJoints(
    avatar: String,
    skeletonPoses: List<Pair<Entity, SkeletonPoseComponent>>,
): Int = when {
    avatar == "whale-portrait.glb" && skeletonPoses.any { (_, p) ->
        val n = p.getJointNames(); "DS_skirtFold_C_UpperR" in n && "DS_skirtFold_L_Upper" in n
    } -> 12
    avatar == "whale-portrait.glb" && skeletonPoses.any { (_, p) ->
        val n = p.getJointNames(); "SkirtFront" in n && "HemFront" in n
    } -> 6
    else -> 0
}

private class LoadedEntityRig(
    val containerEntity: Entity,
    val viewerProbe: Entity,
    val hemTarget: Entity?,
    val holderEntity: Entity,
    val modelEntity: Entity,
    val boundsSize: Vector3,
    val boundsCenter: Vector3,
    val animTarget: Entity?,
    val skinnedMesh: Entity?,
    val skeletonPoses: List<Pair<Entity, SkeletonPoseComponent>>,
    val blendShapes: List<BlendShapeTarget>,
    val meshPlayback: WhaleMeshPlayback?,
    val headJoint: String?,
    val headFlippedY: Boolean,
    val rigPlayer: RigPlayer?,
    val clips: Set<String>,
) {
    var postUpdateSub: Cancellable? = null

    fun withBinding(b: SkeletonBinding): LoadedEntityRig = LoadedEntityRig(
        containerEntity = containerEntity,
        viewerProbe = viewerProbe,
        hemTarget = hemTarget,
        holderEntity = holderEntity,
        modelEntity = modelEntity,
        boundsSize = boundsSize,
        boundsCenter = boundsCenter,
        animTarget = b.animTarget,
        skinnedMesh = b.skinnedMesh,
        skeletonPoses = b.skeletonPoses,
        blendShapes = blendShapes,
        meshPlayback = meshPlayback,
        headJoint = b.headJoint,
        headFlippedY = b.headFlippedY,
        rigPlayer = b.animTarget?.asRigPlayer(),
        clips = b.clips,
    )
}

private fun applyFitTransform(
    model: Entity,
    size: Vector3,
    center: Vector3,
    boxWidthMeters: Float,
    boxDepthMeters: Float,
) {
    if (size.x > 1e-4f && size.y > 1e-4f) {
        val maxDim = maxOf(size.x, size.y)
        val scaleZ = if (size.z > 1e-4f) boxDepthMeters / size.z else Float.MAX_VALUE
        val fitScale = minOf(boxWidthMeters / maxDim, scaleZ)
        if (fitScale.isFinite() && fitScale > 0f) {
            model.components[TransformComponent::class.java]?.apply {
                setScaleVector(Vector3(fitScale, fitScale, fitScale))
                setPosition(
                    Vector3(
                        -center.x * fitScale,
                        -center.y * fitScale,
                        -center.z * fitScale,
                    )
                )
            }
        }
    }
}

@Composable
private fun MascotModelViewport(
    state: VoiceUiState,
    dims: StageDimensions,
    dpPerMeter: Float,
    speechLevel: () -> Float,
    vowel: () -> Vowel,
    onMotion: (Set<String>) -> Unit,
    onRigError: () -> Unit,
    onReact: (PetMove) -> Unit,
    selection: StageModel,
    onModel: (StageModel?) -> Unit,
    canPerform: Boolean,
    onStopPreview: () -> Unit,
    clip: String?,
    onTap: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val avatar = selection.asset.file
    val isPortrait = avatar.endsWith("-portrait.glb")
    var portraitAnimated by remember(avatar) { mutableStateOf(false) }
    val isRig = portraitAnimated || avatar.startsWith("naiwa-animated") || avatar in setOf("whale.glb", "dragon.glb")
    val baseYaw = when {
        isPortrait -> 0f
        isRig -> 22.58f
        avatar == "naiwa-refined.glb" -> 73f
        else -> 50f
    }
    val converter = LocalPhysicalLengthConverter.current
    val boxDp = dims.boxDp.dp
    val depthDp = dims.depthDp.dp
    val boxWidthMeters = remember(converter, boxDp) { converter.dpToLength(boxDp, LengthUnit.Meters) }
    val boxDepthMeters = remember(converter, depthDp) { converter.dpToLength(depthDp, LengthUnit.Meters) }

    val act = petAct(state.mood, state.liveSubtitle, clip)
    val whale = avatar == "whale-portrait.glb"
    val portraitAssets = LocalContext.current.assets
    val attending = whale && act.whaleAttending
    val activeAction = if (attending) null else state.preview?.move?.name ?: state.action
    val display = rememberMotionDisplay()
    val interactive by display.collectAsState()
    LaunchedEffect(whale, interactive, state.preview?.serial) {
        if (whale && !interactive && state.preview != null) onStopPreview()
    }
    val lifecycleOwner = LocalLifecycleOwner.current
    var pose by remember(avatar) { mutableStateOf(Pose()) }
    var pointerGaze by remember(avatar) { mutableStateOf(GazeTarget()) }
    var userGazeTarget by remember(avatar) { mutableStateOf(GazeTarget()) }
    var eyeGaze by remember(avatar) { mutableStateOf(EyeGazeSample()) }
    var loadedRig by remember(avatar) { mutableStateOf<LoadedEntityRig?>(null) }
    var loadError by remember(avatar) { mutableStateOf<String?>(null) }
    var loading by remember(avatar) { mutableStateOf(true) }

    // Observe the actual stage, including fallback and disposal. The filename alone does
    // not prove that SpatialView finished loading and adopted the model.
    DisposableEffect(state.role, state.outfit) {
        onDispose { onModel(null) }
    }
    LaunchedEffect(state.role, state.outfit, selection, loadedRig != null, loadError != null) {
        when {
            loadError != null -> onModel(selection.copy(phase = ModelPhase.FAILED))
            loadedRig == null -> onModel(selection)
            else -> {
                val info = if (whale) withContext(Dispatchers.IO) {
                    readWhaleInfo(portraitAssets, avatar)
                } else null
                onModel(selection.copy(phase = ModelPhase.READY, whale = info))
            }
        }
    }

    val currentAct = rememberUpdatedState(act)
    var playingClip by remember(avatar) { mutableStateOf<String?>(null) }
    val currentAction = rememberUpdatedState(gazeAction(act, activeAction, playingClip, whale))
    val currentStyle = rememberUpdatedState(state.idleStyle)
    val currentViewpoint = rememberUpdatedState(state.viewpoint)
    val currentPointer = rememberUpdatedState(pointerGaze)
    val currentUserGaze = rememberUpdatedState(userGazeTarget)
    val currentFollow = rememberUpdatedState(state.followUserGaze)
    val currentEyeGaze = rememberUpdatedState(eyeGaze)
    val currentPlayingClip = rememberUpdatedState(playingClip)
    val currentVowel = rememberUpdatedState(vowel)
    val currentSpeechLevel = rememberUpdatedState(speechLevel)
    val currentFeeling = rememberUpdatedState(state.feeling)

    MotionEffect(display, avatar) {
        val motion = EyeGazeMotion(whale)
        while (true) {
            val now = withFrameNanos { it }
            val pointer = currentPointer.value
            val userGaze = currentUserGaze.value
            val effectiveTarget = if (pointer.active) pointer else userGaze
            val next = motion.sample(
                nowNs = now,
                act = currentAct.value,
                action = currentAction.value,
                style = currentStyle.value,
                viewpoint = if (currentFollow.value) currentViewpoint.value else "正面",
                pointer = effectiveTarget,
                glance = whale && !pointer.active && currentAction.value == "idle",
            ) ?: continue
            eyeGaze = next
        }
    }
    MotionEffect(display, act, avatar) {
        // The rig owns its motion. Keep the old stage transforms for unrigged assets.
        if (isRig || isPortrait) return@MotionEffect
        val initial = pose
        val start = withFrameNanos { it }
        var previous = -32L
        while (true) {
            val elapsed = withFrameNanos { (it - start) / 1_000_000L }
            if (elapsed - previous < 30) continue
            previous = elapsed
            val transition = if (act == Act.GAGA) 65f else 180f
            pose = initial.toward(poseAt(act, elapsed), (elapsed / transition).coerceAtMost(1f))
        }
    }

    // Per-frame viewer LookAt + Head bone micro-turns in PostSystemUpdate (after built-in skeletal animation).
    val activeRig = loadedRig
    if (activeRig != null && (isRig || isPortrait) && (activeRig.skeletonPoses.isEmpty() || activeRig.animTarget == null)) {
        MotionEffect(display, activeRig) {
            lifecycleOwner.lifecycle.currentStateFlow.first { it.isAtLeast(Lifecycle.State.RESUMED) }
            while (true) {
                withFrameNanos { }
                val binding = bindModelSkeleton(activeRig.modelEntity, needClips = true)
                if (binding.skeletonPoses.isNotEmpty() && binding.animTarget != null) {
                    if (isPortrait) {
                        val hemCount = countPortraitHemJoints(avatar, binding.skeletonPoses)
                        android.util.Log.i("PortraitPreview", "Re-bound ${binding.skeletonPoses.size} skinned meshes, hemJoints=$hemCount, headFlippedY=${binding.headFlippedY}")
                    }
                    portraitAnimated = isPortrait && "idle" in binding.clips
                    onMotion(availableGestures(binding.clips))
                    loadedRig = activeRig.withBinding(binding)
                    break
                }
                delay(150)
            }
        }
    }
    LaunchedEffect(activeRig, boxWidthMeters, boxDepthMeters) {
        val rig = activeRig ?: return@LaunchedEffect
        applyFitTransform(rig.modelEntity, rig.boundsSize, rig.boundsCenter, boxWidthMeters, boxDepthMeters)
        android.util.Log.i(
            "PortraitPreview",
            "Stage size: heightM=${state.characterHeightM}, dpPerMeter=$dpPerMeter, boxDp=${dims.boxDp}, hudZ=${dims.hudZDp}, pickZ=${dims.gestureZDp}, sideDock=${dims.sideDock}, win=${dims.windowWidthDp}x${dims.windowHeightDp}x${dims.windowDepthDp}",
        )
    }
    val hemJoints = remember(activeRig) {
        val poses = if (avatar == "whale-portrait.glb") activeRig?.skeletonPoses.orEmpty() else emptyList()
        val hasVrmSkirt = poses.any { (_, pose) ->
            val names = pose.getJointNames()
            "DS_skirtFold_C_UpperR" in names && "DS_skirtFold_L_Upper" in names
        }
        val hasLegacySkirt = poses.any { (_, pose) ->
            val names = pose.getJointNames()
            "SkirtFront" in names && "HemFront" in names
        }
        when {
            hasVrmSkirt -> listOf(
                // Raise each elbow away from the moving fold on its own side.
                HemJoint("upper_arm.L", 0f, 32f, 1, 12f, Quat(.543944f, .450911f, .556556f, -.437093f)),
                HemJoint("upper_arm.R", 0f, 32f, -1, 12f, Quat(-.543944f, .450911f, .556556f, .437092f)),
                HemJoint("DS_skirtFold_C_UpperR", 68f, 0f, 0, 14f, Quat(0f, 0.9427f, 0f, -0.3337f)),
                HemJoint("DS_skirtFold_C_LowerR", 24f, 0f, 0, 10f, Quat(0f, -0.5027f, 0f, -0.8645f)),
                HemJoint("DS_skirtFold_L_Upper", 64f, 18f, 1, 14f, Quat(0f, 0.9427f, 0f, 0.3337f)),
                HemJoint("DS_skirtFold_L_Lower", 22f, 10f, 1, 10f, Quat(0f, 0.5027f, 0f, -0.8645f)),
                HemJoint("DS_skirtFold_R_Upper", 64f, 18f, -1, 14f, Quat(0f, -0.9427f, 0f, 0.3337f)),
                HemJoint("DS_skirtFold_R_Lower", 22f, 10f, -1, 10f, Quat(0f, -0.5027f, 0f, -0.8645f)),
                HemJoint("DS_skirt_8_01", 50f, 24f, 1, 10f, Quat(0.965f, 0.165f, 0.165f, 0.117f)),
                HemJoint("DS_skirt_6_01", 50f, 24f, -1, 10f, Quat(0.964f, -0.168f, -0.168f, 0.118f)),
                HemJoint("DS_skirt_1_01", 22f, 30f, 1, 12f, Quat(-0.936f, -0.244f, -0.244f, 0.064f)),
                HemJoint("DS_skirt_5_01", 22f, 30f, -1, 12f, Quat(-0.937f, 0.243f, 0.243f, 0.063f)),
            )
            hasLegacySkirt -> listOf(
                HemJoint("SkirtFront", 58f, 0f, 0, 8f),
                HemJoint("HemFront", 85f, 0f, 0, 14f),
                HemJoint("SkirtRight", 16f, 8f, 1, 4f),
                HemJoint("HemRight", 16f, 12f, 1, 6f),
                HemJoint("SkirtLeft", 16f, 8f, -1, 4f),
                HemJoint("HemLeft", 16f, 12f, -1, 6f),
            )
            else -> emptyList()
        }
    }
    val grip = remember(activeRig) { HemGrip() }
    val vrmHem = hemJoints.firstOrNull()?.name == "upper_arm.L"
    val hemEnabled = hemJoints.isNotEmpty() && canPullHem(playingClip, vrmHem)
    val currentHemEnabled = rememberUpdatedState(hemEnabled)
    val mayStand = vrmHem && act == Act.IDLE && activeAction == null && clip == null
    if (activeRig != null) {
        MotionEffect(display, activeRig) {
            val cloth = HemMotion()
            var hemMoving = false
            val released = HemPull()
            val scene = activeRig.skinnedMesh?.scene ?: activeRig.containerEntity.scene ?: return@MotionEffect
            val follower = UserHeadFollower()
            val target = activeRig.viewerProbe.components[LookAtComponent::class.java]
            val identity = Quat.identity()
            var readProbe = target != null
            var probeLogged = false
            target?.setViewerAsTarget()
            val dynamics = if (vrmHem) WhaleDynamics(activeRig.skeletonPoses) else null
            // Body carries the arms and the skirt mesh carries all hem weights.
            // Include Body for the physics readback. Preserve the full fallback for other exports.
            val hemPoses = if (vrmHem) {
                val body = activeRig.skeletonPoses.singleOrNull { it.first.getName() == "Body" }
                val skirt = activeRig.skeletonPoses.singleOrNull { it.first.getName() == "Spring_59_skirt" }
                if (body != null && skirt != null) listOf(body, skirt) else activeRig.skeletonPoses
            } else activeRig.skeletonPoses
            val authoredLids = setOf("sleep", "wink", "yawn", "slowBlink")
            val mouth = SpeechMouth()
            val headStates = mutableMapOf<SkeletonPoseComponent, Pair<Quat, Quat>>()
            val subscription = scene.subscribe(AnimationEvents.PostSystemUpdate::class.java) { event ->
                val suppressed = suppressGaze(currentAct.value, currentAction.value, whale)
                val q = if (readProbe && currentFollow.value && !suppressed) {
                    try {
                        activeRig.viewerProbe.convertRotationTo(identity, activeRig.containerEntity)
                    } catch (failure: Exception) {
                        readProbe = false
                        follower.reset()
                        android.util.Log.w("NaiwaRig", "Using volume viewpoint", failure)
                        identity
                    }
                } else identity
                val userPose = follower.step(
                    dtSec = event.deltaTime,
                    qx = q.x, qy = q.y, qz = q.z, qw = q.w,
                    enabled = currentFollow.value,
                    suppressed = suppressed,
                    viewpoint = currentViewpoint.value,
                    fallbackYawDeg = currentEyeGaze.value.headYaw,
                    fallbackPitchDeg = currentEyeGaze.value.headPitch,
                )
                if (BuildConfig.DEBUG && !probeLogged && userPose.probeActive) {
                    probeLogged = true
                    android.util.Log.i(
                        "NaiwaRig",
                        "Viewer probe active: neck=(${userPose.neckYawDeg}, ${userPose.neckPitchDeg}) gaze=(${userPose.gazeTarget.x}, ${userPose.gazeTarget.y})",
                    )
                }
                userGazeTarget = userPose.gazeTarget
                dynamics?.restoreRotations()
                val skelPoses = activeRig.skeletonPoses
                if (skelPoses.isNotEmpty() && hemJoints.isNotEmpty()) {
                    val targetPull = if (currentHemEnabled.value) grip.target else released
                    val pull = if (vrmHem && !currentHemEnabled.value) {
                        cloth.reset()
                        released
                    } else cloth.step(event.deltaTime, targetPull)
                    for (hemJoint in hemJoints) hemJoint.updateAll(hemPoses, pull)
                    if (BuildConfig.DEBUG) {
                        val moving = pull.lift > .015f || abs(pull.side) > .015f
                        if (moving && !hemMoving) android.util.Log.i("PortraitPreview",
                            "Hem applied: clip=${currentPlayingClip.value}, meshes=${hemPoses.size}")
                        hemMoving = moving
                    }
                }
                val joint = activeRig.headJoint
                if (skelPoses.isNotEmpty() && joint != null &&
                    (headStates.isNotEmpty() || abs(userPose.neckYawDeg) > 0.05f || abs(userPose.neckPitchDeg) > 0.05f)
                ) {
                    val delta = EulerAngles(
                        pitch = if (activeRig.headFlippedY) -userPose.neckPitchDeg else userPose.neckPitchDeg,
                        yaw = userPose.neckYawDeg,
                        roll = 0f,
                    ).toQuat()
                    val headSnapshots = skelPoses.mapNotNull { (_, skel) ->
                        val raw = skel.getJointTransform(joint)?.quaternion ?: return@mapNotNull null
                        val prev = headStates[skel]
                        // A joint without a new authored key may retain our last write.
                        val unchanged = prev != null && abs(raw.x * prev.first.x + raw.y * prev.first.y +
                            raw.z * prev.first.z + raw.w * prev.first.w) > .9999999f
                        skel to (if (unchanged) prev.second else raw)
                    }
                    for ((skel, base) in headSnapshots) {
                        val result = base * delta
                        if (skel.setJointRotation(joint, result)) {
                            headStates[skel] = result to base
                        }
                    }
                }
                val voiceVal = currentSpeechLevel.value().coerceIn(0f, 1f)
                if (activeRig.blendShapes.isNotEmpty()) {
                    val clipName = currentPlayingClip.value
                    val blinkVal = currentEyeGaze.value.blink.coerceIn(0f, 1f)
                    val updateMouth = if (whale) mouth.stepWhale(
                        event.deltaTime, voiceVal, currentVowel.value(), currentAct.value
                    ) else mouth.step(
                        event.deltaTime, voiceVal, currentVowel.value(), currentAct.value == Act.LISTEN
                    )
                    if (activeRig.meshPlayback != null) {
                        activeRig.meshPlayback.apply(
                            blinkVal.takeUnless { clipName in authoredLids },
                            mouth.takeIf { updateMouth },
                        )
                    } else for (bs in activeRig.blendShapes) {
                        if ("EA_blink" in bs.names && clipName !in authoredLids) {
                            bs.controller.setBlendShapeWeight("EA_blink", blinkVal)
                        }
                        if (updateMouth) for (v in Vowel.entries) {
                            if (v.key in bs.names) bs.controller.setBlendShapeWeight(v.key, mouth[v])
                        }
                    }
                }
                dynamics?.step(
                    event.deltaTime, currentPlayingClip.value,
                    if (currentAct.value == Act.TALK) voiceVal else 0f, currentFeeling.value,
                    activeRig.meshPlayback?.greetingFold ?: 0f,
                )
            }
            activeRig.postUpdateSub = subscription
            try {
                awaitCancellation()
            } finally {
                subscription.cancel()
                userGazeTarget = GazeTarget()
                if (activeRig.postUpdateSub === subscription) {
                    activeRig.postUpdateSub = null
                    target?.clearTarget()
                    dynamics?.close()
                    grip.reset()
                    if (whale) {
                        pointerGaze = GazeTarget()
                        eyeGaze = EyeGazeSample()
                        if (activeRig.meshPlayback != null) {
                            activeRig.meshPlayback.reset()
                        } else for (bs in activeRig.blendShapes) {
                            for (v in Vowel.entries) if (v.key in bs.names) bs.controller.setBlendShapeWeight(v.key, 0f)
                            if ("EA_blink" in bs.names) bs.controller.setBlendShapeWeight("EA_blink", 0f)
                        }
                    }
                    if (activeRig.skeletonPoses.isNotEmpty()) {
                        for (hemJoint in hemJoints) hemJoint.updateAll(hemPoses, released)
                    }
                    val joint = activeRig.headJoint
                    if (joint != null) {
                        for ((skel, statePair) in headStates) {
                            skel.setJointRotation(joint, statePair.second)
                        }
                    }
                }
            }
        }
    }

    val interaction = Modifier.stageInteraction(
        label = if (state.preview == null) "${state.characterName}表演" else "停止表演",
        canTap = canPerform,
        canReact = isRig && state.canPreview && activeAction == null && clip == null,
        allowHover = state.idleStyle != IdleStyle.QUIET,
        onTap = onTap,
        onReact = onReact,
        onDrop = { onReact(state.role.landingMove()) },
        onGaze = { pointerGaze = it },
        regionalTap = vrmHem && act == Act.IDLE && playingClip != "sitSeiza",
        interactive = !whale || interactive,
        hemEnabled = mayStand || hemEnabled,
        grip = grip,
        hemPose = pose,
        hemExtentDp = dims.boxDp,
    )
    Box(
        modifier = modifier,
        contentAlignment = Alignment.Center,
    ) {
        androidx.compose.runtime.key(avatar) {
            var alive by remember { mutableStateOf(true) }
            DisposableEffect(avatar) {
                onDispose {
                    alive = false
                    val rig = loadedRig
                    loadedRig = null
                    if (rig != null) {
                        rig.postUpdateSub?.cancel()
                        rig.postUpdateSub = null
                        for ((mesh, _) in rig.skeletonPoses) {
                            runCatching { mesh.components.remove(SkeletonPoseComponent::class.java) }
                        }
                        for (bs in rig.blendShapes) {
                            runCatching { bs.entity.components.remove(BlendShapeControllerComponent::class.java) }
                        }
                        runCatching { rig.containerEntity.destroy(recursively = true) }
                    }
                }
            }

            SpatialView(
                modifier = interaction.placement
                    .hemDragTarget(activeRig?.hemTarget, mayStand || hemEnabled, dims.boxDp, grip)
                    .rotate3D(pose.roll, RotationAxis3D(0f, 0f, 1f))
                    .rotate3D(pose.pitch, RotationAxis3D(1f, 0f, 0f))
                    .rotate3D(pose.yaw, RotationAxis3D(0f, 1f, 0f))
                    .size(boxDp)
                    .depth(depthDp)
                    .graphicsLayer {
                        translationX = pose.side.dp.toPx()
                        translationY = -pose.lift.dp.toPx()
                        scaleX = pose.scale
                        scaleY = pose.scale
                    },
                initial = { content, _ ->
                    loading = true
                    loadError = null
                    onMotion(emptySet())
                    var adopted = false
                    var model: Entity? = null
                    val container = Entity()
                    val probe = Entity()
                    val holder = Entity()
                    try {
                        val needsForegroundWait = !lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)
                        if (needsForegroundWait) {
                            lifecycleOwner.lifecycle.currentStateFlow.first { it.isAtLeast(Lifecycle.State.RESUMED) }
                            delay(200)
                            if (!alive) return@SpatialView
                        }
                        val tracks = withContext(Dispatchers.IO) {
                            model = Entity.load("asset://$avatar")
                            if (whale) loadWhaleTracks(portraitAssets, avatar) else null
                        }
                        if (!alive) return@SpatialView
                        val loadedModel = checkNotNull(model)
                        container.components.set(TransformComponent())
                        probe.components.set(TransformComponent())
                        probe.components.set(LookAtComponent().apply {
                            alignLocalUpToWorldUp = true
                            lookAtForwardDirection = LookAtForwardDirection.POSITIVE_Z
                        })
                        holder.components.set(TransformComponent().apply {
                            setEulerAngles(EulerAngles(pitch = 0f, yaw = baseYaw, roll = 0f))
                        })
                        holder.addChild(loadedModel)
                        // The viewer probe must never transform the avatar or its children.
                        container.addChild(holder)
                        container.addChild(probe)
                        content.addEntity(container)

                        // Fit model inside the volumetric box (mirrors Resizability.FitInside).
                        val bounds = loadedModel.getVisualBounds(loadedModel, recursive = true, enabledOnly = false)
                        val size = bounds.size
                        val center = bounds.center
                        applyFitTransform(loadedModel, size, center, boxWidthMeters, boxDepthMeters)

                        var binding = bindModelSkeleton(loadedModel, needClips = isRig || isPortrait)
                        val maxAttempts = if (isRig || isPortrait) 3 else 1
                        var attempt = 1
                        while (attempt < maxAttempts && (binding.skeletonPoses.isEmpty() || binding.animTarget == null)) {
                            android.util.Log.w("PortraitPreview", "Skeleton binding pending on attempt $attempt/$maxAttempts (bound=${binding.skeletonPoses.size}, animRoot=${binding.animTarget != null}), retrying...")
                            delay(100)
                            if (!alive) return@SpatialView
                            binding = bindModelSkeleton(loadedModel, needClips = isRig || isPortrait)
                            attempt++
                        }
                        val allEntities = mutableListOf<Entity>()
                        collectEntities(loadedModel, allEntities)
                        val blendShapes = mutableListOf<BlendShapeTarget>()
                        for (entity in allEntities) {
                            val names = runCatching {
                                entity.components[ModelComponent::class.java]?.mesh?.getBlendShapeNames()
                            }.getOrNull().orEmpty()
                            if (names.isNotEmpty()) {
                                val controller = BlendShapeControllerComponent()
                                entity.components.set(controller)
                                blendShapes.add(BlendShapeTarget(entity, controller, names.toSet()))
                            }
                        }
                        if (isPortrait) {
                            val hemCount = countPortraitHemJoints(avatar, binding.skeletonPoses)
                            android.util.Log.i("PortraitPreview", "Loaded $avatar")
                            android.util.Log.i("PortraitPreview", "Bound ${binding.skeletonPoses.size} skinned meshes, hemJoints=$hemCount, headFlippedY=${binding.headFlippedY}")
                            if (blendShapes.isNotEmpty()) {
                                android.util.Log.i("PortraitPreview", "Bound BlendShapes: ${blendShapes.maxOf { it.names.size }} (${blendShapes.size} meshes)")
                            }
                        }
                        portraitAnimated = isPortrait && "idle" in binding.clips
                        onMotion(availableGestures(binding.clips))
                        loadedRig = LoadedEntityRig(
                            containerEntity = container,
                            viewerProbe = probe,
                            hemTarget = if (avatar == "whale-portrait.glb" && "sitSeiza" in binding.clips)
                                attachHemTarget(loadedModel, size, center) else null,
                            holderEntity = holder,
                            modelEntity = loadedModel,
                            boundsSize = size,
                            boundsCenter = center,
                            animTarget = binding.animTarget,
                            skinnedMesh = binding.skinnedMesh,
                            skeletonPoses = binding.skeletonPoses,
                            blendShapes = blendShapes,
                            meshPlayback = tracks?.let {
                                val shadow = allEntities.singleOrNull { it.getName() == "ContactShadow" }
                                WhaleMeshPlayback(it, blendShapes, shadow?.components?.get(TransformComponent::class.java))
                            },
                            headJoint = binding.headJoint,
                            headFlippedY = binding.headFlippedY,
                            rigPlayer = binding.animTarget?.asRigPlayer(),
                            clips = binding.clips,
                        )
                        adopted = true
                    } catch (cancel: CancellationException) {
                        throw cancel
                    } catch (failure: Exception) {
                        if (!alive) return@SpatialView
                        if (selection.asset != AvatarAsset.BASIC) {
                            android.util.Log.w("NaiwaRig", "Load failed: ${failure.message}", failure)
                            onRigError()
                        } else {
                            loadError = "请检查应用资源"
                        }
                    } finally {
                        if (!adopted) {
                            runCatching { container.destroy(recursively = true) }
                            if (model?.hasParent() == false) {
                                runCatching { model?.destroy(recursively = true) }
                            }
                        }
                        if (alive) loading = false
                    }
                },
            )

            if (loading) {
                CircularProgressIndicator()
            } else if (loadError != null && !(isRig || isPortrait)) {
                Text(
                    text = "模型加载失败 $loadError",
                    style = PicoTheme.typography.bodySmall,
                    color = PicoTheme.colorScheme.error,
                )
            }

            val rigPlayer = activeRig?.rigPlayer
            if (isRig && rigPlayer != null) {
                PlayPet(
                    display = display,
                    player = rigPlayer,
                    modelKey = activeRig,
                    role = state.role,
                    onPlaying = { playingClip = it },
                    act = act,
                    // Request the usual safe seated exit, then hold idle for the whole drag.
                    action = if (mayStand && grip.active) "idle" else activeAction,
                    step = if (attending) 0L else state.preview?.serial ?: state.actionSerial,
                    style = state.idleStyle,
                    feeling = state.feeling,
                    reactionId = state.reactionId,
                    speechLevel = speechLevel,
                    meshPlayback = activeRig.meshPlayback,
                    nativeFace = activeRig.blendShapes.any { bs -> Vowel.entries.all { it.key in bs.names } },
                    blinkLevel = { eyeGaze.blink },
                    gazeX = { eyeGaze.gazeX },
                    gazeY = { eyeGaze.gazeY },
                    fallback = onRigError,
                )
            }
        }
        // This surface must stay behind the controls even in life-size mode.
        Box(
            modifier = Modifier
                .fillMaxSize()
                .offset(z = dims.gestureZDp.dp)
                .then(interaction.input),
        )
    }
}

@Composable
private fun MascotDock(
    state: VoiceUiState,
    dims: StageDimensions,
    onCycleSize: () -> Unit,
    onStartListening: () -> Unit,
    onTogglePanel: () -> Unit,
    onExitApp: () -> Unit,
) {
    val colors = PicoTheme.colorScheme
    val shape = RoundedCornerShape(30.dp)
    val textOnly = state.phase == ConnectionPhase.CONNECTED && !state.audioInput
    val listeningActive = state.phase == ConnectionPhase.CONNECTED && !state.isMuted &&
        state.audioInput && state.hasMicPermission
    val connecting = state.phase == ConnectionPhase.CONNECTING ||
        state.phase == ConnectionPhase.PAIRING || state.phase == ConnectionPhase.VOICE_CONNECTING
    val voiceError = state.phase == ConnectionPhase.VOICE_ERROR

    val listenLabel = when {
        textOnly -> "文字模式"
        listeningActive -> "正在听…"
        connecting -> "连接中…"
        voiceError -> "重试语音"
        else -> "开始听指令"
    }
    val listenColors = when {
        voiceError -> ButtonDefaults.buttonColors(
            containerColor = colors.alert,
            contentColor = colors.labelPrimaryLight,
        )
        listeningActive -> ButtonDefaults.buttonColors(
            containerColor = colors.passable.copy(alpha = 0.28f),
            contentColor = colors.labelPrimary,
        )
        else -> ButtonDefaults.buttonColors(
            containerColor = colors.interaction,
            contentColor = colors.labelPrimaryLight,
        )
    }

    Row(
        modifier = Modifier
            .offsetXY(dims.dockXDp.dp, (-dims.dockRiseDp).dp)
            .offset(z = dims.hudZDp.dp)
            .clip(shape)
            .backgroundMaterial(enable = true, style = Material.Regular)
            .background(colors.fillTertiary.copy(alpha = 0.25f), shape)
            .border(1.dp, colors.dividerLine, shape)
            .padding(8.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Button(
            onClick = onStartListening,
            enabled = !textOnly,
            size = ButtonDefaults.Regular,
            colors = listenColors,
            leadingIcon = {
                VoiceIcon(
                    glyph = if (connecting) Glyph.Wave else Glyph.Mic,
                    size = 18.dp,
                )
            },
        ) {
            Text(listenLabel)
        }

        Button(
            onClick = onTogglePanel,
            size = ButtonDefaults.Regular,
            colors = if (state.isPanelOpen) {
                ButtonDefaults.buttonColors(
                    containerColor = colors.fillSecondary,
                    contentColor = colors.labelPrimary,
                )
            } else {
                ButtonDefaults.buttonColors(
                    containerColor = colors.fillTertiary,
                    contentColor = colors.labelPrimary,
                )
            },
            leadingIcon = { VoiceIcon(Glyph.Panel, size = 18.dp) },
        ) {
            Text(if (state.isPanelOpen) "关闭面板" else "打开面板")
        }

        Button(
            onClick = onCycleSize,
            size = ButtonDefaults.Regular,
            colors = ButtonDefaults.buttonColors(
                containerColor = colors.fillTertiary,
                contentColor = colors.labelPrimary,
            ),
        ) {
            val sizeLabel = if (state.characterHeightM >= 1.55f) "等身" else "${(state.characterHeightM * 100).roundToInt()}cm"
            Text(sizeLabel)
        }

        Button(
            onClick = onExitApp,
            size = ButtonDefaults.Regular,
            colors = ButtonDefaults.buttonColors(
                containerColor = colors.error.copy(alpha = 0.22f),
                contentColor = colors.error,
            ),
            leadingIcon = { VoiceIcon(Glyph.Power, size = 18.dp) },
        ) {
            Text("退出")
        }
    }
}

internal fun resolveMascotSubtitle(state: VoiceUiState, laughing: Boolean): String = when {
    state.preview?.tapLine != null && !state.voiceActive -> state.preview.tapLine
    state.preview?.isBreak == true -> "一起伸个懒腰，休息一下吧。"
    state.preview != null -> "${state.preview.move.label}  ·  ${state.preview.number} / ${state.preview.total}"
    laughing -> "哈哈哈哈~"
    state.taskNotice.isNotBlank() && state.mood !in listOf(PetMood.LISTENING, PetMood.SPEAKING) -> state.taskNotice
    state.liveSubtitle.isNotBlank() -> state.liveSubtitle
    state.phase == ConnectionPhase.ERROR || state.phase == ConnectionPhase.VOICE_ERROR -> state.statusDetail
    state.phase == ConnectionPhase.CONNECTING || state.phase == ConnectionPhase.PAIRING -> state.statusDetail
    state.phase == ConnectionPhase.VOICE_CONNECTING ->
        if (state.statusDetail.startsWith("正在")) state.statusDetail else "正在连接语音…"
    state.mood == PetMood.LISTENING -> "我在听，请说…"
    state.mood == PetMood.RECOGNIZING -> "听到啦…"
    state.mood == PetMood.THINKING -> "让我想想…"
    state.mood == PetMood.WORKING -> "正在电脑上处理…"
    state.mood == PetMood.ERROR -> "刚才没处理好"
    else -> ""
}

private fun resolveMascotBadge(state: VoiceUiState, laughing: Boolean): String = when {
    state.preview != null -> "点我停止"
    laughing -> state.characterName
    state.phase == ConnectionPhase.ERROR || state.phase == ConnectionPhase.VOICE_ERROR -> "${state.characterName} · 异常"
    state.phase == ConnectionPhase.PAIRING -> "${state.characterName} · 等待配对"
    state.phase == ConnectionPhase.CONNECTING || state.phase == ConnectionPhase.VOICE_CONNECTING -> "${state.characterName} · 连接中"
    state.mood == PetMood.SPEAKING -> "${state.characterName} · 正在说话"
    state.mood == PetMood.LISTENING -> "${state.characterName} · 聆听中"
    state.mood == PetMood.WORKING -> "${state.characterName} · 电脑处理中"
    state.mood == PetMood.THINKING -> "${state.characterName} · 思考中"
    state.mood == PetMood.IDLE -> "${state.characterName} · ${state.feeling.label}"
    else -> state.characterName
}
