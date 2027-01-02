package com.example.picospatialdemo.pa7f3c912.ui.voice

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.ConnectionBar
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.ControlBar
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.Glyph
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.TranscriptPanel
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.VoiceIcon
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.WorkspaceBar
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.VersionDialog
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.ConsolePanel
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.MotionPanel
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.SpacePanel
import com.pico.spatial.ui.design.PicoTheme
import androidx.compose.ui.res.stringResource
import com.example.picospatialdemo.pa7f3c912.BuildConfig
import com.example.picospatialdemo.pa7f3c912.R
import com.pico.spatial.ui.design.Text

@Composable
fun VoicePanelScreen(
    viewModel: VoiceViewModel,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val preferences = remember(context) { context.getSharedPreferences("voice", Context.MODE_PRIVATE) }
    var tab by rememberSaveable { mutableStateOf(0) }
    var consoleId by rememberSaveable { mutableStateOf("") }
    var showVersion by rememberSaveable { mutableStateOf(false) }
    if (showVersion) VersionDialog(state) { showVersion = false }

    val permissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        viewModel.onEvent(Event.MicPermissionUpdated(it))
        if (it && state.phase == ConnectionPhase.CONNECTED && state.isMuted) {
            viewModel.onEvent(Event.ToggleMuteClicked)
        }
    }

    LaunchedEffect(Unit) {
        val granted = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        viewModel.onEvent(Event.MicPermissionUpdated(granted))
    }

    DisposableEffect(lifecycleOwner) {
        viewModel.onEvent(Event.PanelVisibilityChanged(true))
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_DESTROY) {
                viewModel.onEvent(Event.PanelVisibilityChanged(false))
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            viewModel.onEvent(Event.PanelVisibilityChanged(false))
        }
    }

    val dispatch: (Event) -> Unit = { event ->
        if (event is Event.ChangeRole) preferences.edit().putString("role", event.role.id).apply()
        if (event is Event.ChangeOutfit) {
            preferences.edit().putString("headwear", event.outfit.headwear.name)
                .putBoolean("studio", event.outfit.studio).apply()
        }
        if (event is Event.BreakReminders) {
            preferences.edit().putBoolean("breakReminders", event.enabled).apply()
        }
        if (event is Event.ChangeCharacterHeight) {
            preferences.edit().putFloat("characterHeightM", clampCharacterHeight(event.meters)).apply()
        }
        if (event is Event.ChangeIdleStyle) {
            preferences.edit().putString("idleStyle", event.style.name).apply()
        }
        if (event is Event.ServerAddressChanged) {
            preferences.edit().putString("address", event.value).apply()
        }
        viewModel.onEvent(event)
    }

    val colors = PicoTheme.colorScheme
    val connected = state.phase == ConnectionPhase.CONNECTED
    val status = when (state.phase) {
        ConnectionPhase.CONNECTED -> when {
            !state.audioInput || !state.hasMicPermission -> "文字模式"
            state.isMuted -> "已静音"
            state.localAgent -> "本地助手"
            else -> "实时语音"
        }
        ConnectionPhase.CONNECTING -> if (state.retrySeconds > 0) "${state.retrySeconds} 秒后重连" else "连接电脑中"
        ConnectionPhase.PAIRING -> if (state.pairingCode.isNotBlank()) "配对码 ${state.pairingCode}" else "等待配对"
        ConnectionPhase.VOICE_CONNECTING -> "电脑已连接"
        ConnectionPhase.VOICE_ERROR -> "语音不可用"
        ConnectionPhase.DISCONNECTED -> "未连接"
        ConnectionPhase.ERROR -> "连接失败"
    }
    val statusColor = when {
        state.phase == ConnectionPhase.ERROR -> colors.error
        state.phase == ConnectionPhase.CONNECTING || state.phase == ConnectionPhase.PAIRING ||
            (connected && state.isMuted) -> colors.alert
        state.pcConnected -> colors.interaction
        else -> colors.labelSecondary
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            VoiceIcon(Glyph.Wave, tint = colors.interaction, size = 20.dp)
            Column(Modifier.clickable(onClickLabel = "查看版本与模型") { showVersion = true }) {
                Text(stringResource(R.string.console_title), style = PicoTheme.typography.titleMedium)
                Text("PICO · v${BuildConfig.VERSION_NAME} · 诊断 ›", style = PicoTheme.typography.labelSmall, color = colors.interaction)
            }
            Box(Modifier.size(8.dp).background(statusColor, CircleShape))
            Text(status, style = PicoTheme.typography.labelMedium, color = colors.labelPrimary)
            Text(
                text = state.serverAddress,
                style = PicoTheme.typography.bodySmall,
                color = colors.labelSecondary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
            ConnectionBar(
                state = state,
                onEvent = dispatch,
                onRequestMicPermission = { permissionLauncher.launch(Manifest.permission.RECORD_AUDIO) },
            )
        }
        WorkspaceBar(state, tab, {
            if (it == 4) consoleId = ""
            tab = it
        }, dispatch)
        if (tab == 0 && state.taskNotice.isNotBlank()) {
            Text(
                text = state.taskNotice + if (state.noticeConsoleId == null) "   ·   查看任务详情 ›" else "   ·   查看 CLI ›",
                modifier = Modifier.fillMaxWidth().clickable {
                    consoleId = state.noticeConsoleId.orEmpty()
                    tab = if (consoleId.isEmpty()) 1 else 4
                }.padding(8.dp),
                style = PicoTheme.typography.labelMedium,
                color = colors.interaction,
            )
        }
        if (tab == 4) {
            ConsolePanel(state, consoleId, { consoleId = it }, dispatch, Modifier.weight(1f))
        } else if (tab == 3) {
            SpacePanel(state, Modifier.weight(1f)) { question, jpeg ->
                viewModel.sendImage(question, jpeg, state.visionModel, state.serverAddress).also {
                    if (it) tab = 0
                }
            }
        } else if (tab == 2) {
            MotionPanel(state, dispatch, Modifier.weight(1f))
        } else {
            TranscriptPanel(state, tab == 1, dispatch, Modifier.weight(1f)) {
                consoleId = it
                tab = 4
            }
            ControlBar(state) { event ->
                dispatch(event)
                if (event == Event.SendTextClicked && viewModel.uiState.value.draftText.isEmpty()) tab = 0
            }
        }
    }
}
