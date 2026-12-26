package com.example.picospatialdemo.pa7f3c912.ui.voice.components

import android.media.MediaPlayer
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.runtime.withFrameNanos
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import com.example.picospatialdemo.pa7f3c912.ui.voice.PetMove
import com.example.picospatialdemo.pa7f3c912.ui.voice.IdleStyle
import com.pico.spatial.ui.platform.LocalVolumeViewPointManager
import com.pico.spatial.ui.foundation.content.orientation
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.domain.model.PetMood
import com.example.picospatialdemo.pa7f3c912.ui.voice.VoiceUiState
import com.pico.spatial.ui.design.Button
import com.pico.spatial.ui.design.ButtonDefaults
import com.pico.spatial.ui.design.CircularProgressIndicator
import com.pico.spatial.ui.design.PicoTheme
import com.pico.spatial.ui.design.Text
import com.pico.spatial.ui.foundation.content.Model
import com.pico.spatial.ui.foundation.content.ModelLoadingState
import com.pico.spatial.ui.foundation.content.Resizability
import com.pico.spatial.ui.foundation.content.Source
import com.pico.spatial.ui.foundation.content.SpatialModelView
import com.pico.spatial.ui.foundation.effect3d.rotate3D
import com.pico.spatial.ui.foundation.geometry.RotationAxis3D
import com.pico.spatial.ui.foundation.layout.depth
import com.pico.spatial.ui.foundation.layout.offset
import com.pico.spatial.ui.foundation.material.backgroundMaterial
import com.pico.spatial.ui.platform.Material
import kotlinx.coroutines.delay

internal fun availableGestures(clips: Set<String>): Set<String> =
    if ("idle" in clips) PetMove.entries.map { it.name }.filterTo(mutableSetOf()) { it in clips }
    else emptySet()

@Composable
fun MascotStage(
    state: VoiceUiState,
    speechLevel: () -> Float,
    onMotion: (Set<String>) -> Unit,
    onStopPreview: () -> Unit,
    onViewpoint: (String) -> Unit,
    onReact: (PetMove) -> Unit,
    onSignature: () -> Unit,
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
    val variant = if (state.role.id != "naiwa") "${state.role.id}.glb" else "naiwa-animated-${state.outfit.frame.toInt()}.glb"
    val portrait = "${state.role.id}-portrait.glb"
    var portraitFailed by remember(portrait) { mutableStateOf(false) }
    var rigFailed by remember(variant) { mutableStateOf(false) }
    val avatar = when {
        !portraitFailed && portrait in files -> portrait
        !rigFailed && variant in files -> variant
        !rigFailed && RIG in files -> RIG
        "naiwa-refined.glb" in files -> "naiwa-refined.glb"
        else -> "naiwa.glb"
    }
    val online = state.phase == ConnectionPhase.CONNECTED && state.audioInput && !state.isMuted
    val clips = remember(files, state.role) { if (state.role.id != "naiwa") emptyList() else listOf("naiwa-gaga.wav", "nailong-laugh.mp3").filter { it in files } }
    val canPerform = state.mood == PetMood.IDLE && (online || clips.isNotEmpty())
    var nextClip by remember { mutableStateOf(0) }
    var playing by remember(canPerform, online, state.preview != null) { mutableStateOf<String?>(null) }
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

    Column(
        modifier = modifier
            .rotate3D { direction.orientation }
            .fillMaxSize()
            .padding(horizontal = 16.dp, vertical = 10.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        MascotSubtitleArea(
            state = state,
            clip = clip,
            modifier = Modifier
                .fillMaxWidth()
                .height(108.dp),
        )

        MascotModelViewport(
            state = state,
            onMotion = onMotion,
            onRigError = {
                onMotion(emptySet())
                if (avatar == portrait) portraitFailed = true else rigFailed = true
            },
            onReact = onReact,
            avatar = avatar,
            canPerform = canPerform || state.preview != null,
            speechLevel = speechLevel,
            clip = clip,
            onTap = {
                when {
                    state.preview != null -> onStopPreview()
                    online -> onSignature()
                    playing != null -> playing = null
                    else -> {
                        playing = clips[nextClip]
                        nextClip = (nextClip + 1) % clips.size
                    }
                }
            },
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth(),
        )

        MascotFootDock(
            state = state,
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
    modifier: Modifier = Modifier,
) {
    val colors = PicoTheme.colorScheme
    val subtitleText = if (clip == "naiwa-gaga.wav" || (state.role.id == "naiwa" && state.action == "gaga")) "嘎嘎滴辣虾！" else resolveMascotSubtitle(state, clip != null)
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
                    .offset(z = 36.dp)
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

@Composable
private fun MascotModelViewport(
    state: VoiceUiState,
    speechLevel: () -> Float,
    onMotion: (Set<String>) -> Unit,
    onRigError: () -> Unit,
    onReact: (PetMove) -> Unit,
    avatar: String,
    canPerform: Boolean,
    clip: String?,
    onTap: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val isPortrait = avatar.endsWith("-portrait.glb")
    val isRig = avatar == "whale-portrait.glb" || avatar.startsWith("naiwa-animated") || avatar in setOf("whale.glb", "dragon.glb")
    val act = petAct(state.mood, state.liveSubtitle, clip)
    var pose by remember(avatar) { mutableStateOf(Pose()) }
    LaunchedEffect(act, avatar) {
        // The rig owns its motion. Keep the old stage transforms for unrigged assets.
        if (isRig || isPortrait) return@LaunchedEffect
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

    Box(
        modifier = modifier.stageInteraction(
            label = if (state.preview == null) "${state.characterName}表演" else "停止表演",
            canTap = canPerform,
            canReact = isRig && state.canPreview && state.preview == null && clip == null,
            allowHover = state.idleStyle != IdleStyle.QUIET,
            onTap = onTap, onReact = onReact,
        ),
        contentAlignment = Alignment.Center,
    ) {
        androidx.compose.runtime.key(avatar) {
            SpatialModelView(
                modifier = Modifier
                    .rotate3D(pose.roll, RotationAxis3D(0f, 0f, 1f))
                    .rotate3D(pose.pitch, RotationAxis3D(1f, 0f, 0f))
                    .rotate3D((when {
                        isPortrait -> 0f
                        isRig -> 22.58f
                        avatar == "naiwa-refined.glb" -> 73f
                        else -> 50f
                    }) + pose.yaw, RotationAxis3D(0f, 1f, 0f))
                    .size(320.dp)
                    .depth(240.dp)
                    .graphicsLayer {
                        translationX = pose.side.dp.toPx()
                        translationY = -pose.lift.dp.toPx()
                        scaleX = pose.scale
                        scaleY = pose.scale
                    },
                source = Source.assets(avatar),
                resizability = Resizability.FitInside,
            ) { modelState ->
                when (modelState) {
                    is ModelLoadingState.Loading -> {
                        LaunchedEffect(Unit) { onMotion(emptySet()) }
                        CircularProgressIndicator()
                    }
                    is ModelLoadingState.Error -> if (isRig || isPortrait) {
                        LaunchedEffect(Unit) {
                            android.util.Log.w("NaiwaRig", "Load failed: ${modelState.reason}")
                            onRigError()
                        }
                    } else Text(
                        text = "模型加载失败 ${modelState.reason}",
                        style = PicoTheme.typography.bodySmall,
                        color = PicoTheme.colorScheme.error,
                    )

                    is ModelLoadingState.Success -> {
                        Model(model = modelState.model)
                        LaunchedEffect(modelState.model) {
                            val clips = if (isRig) runCatching {
                                modelState.model.animationPlayer?.getAnimationResources()
                                    ?.map { it.getName() }?.toSet().orEmpty()
                            }.getOrDefault(emptySet()) else emptySet()
                            onMotion(availableGestures(clips))
                        }
                        if (isRig) {
                            PlayPet(modelState.model, act, state.preview?.move?.name ?: state.action,
                                state.preview?.serial ?: state.actionSerial, state.idleStyle,
                                state.feeling, state.reactionId, speechLevel, onRigError)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun MascotFootDock(
    state: VoiceUiState,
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
            .offset(z = 40.dp)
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

private fun resolveMascotSubtitle(state: VoiceUiState, laughing: Boolean): String = when {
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
