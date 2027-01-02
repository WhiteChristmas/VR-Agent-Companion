package com.example.picospatialdemo.pa7f3c912.ui.voice

import android.Manifest
import android.app.NotificationManager
import android.media.AudioManager
import androidx.compose.ui.platform.LocalView
import com.example.picospatialdemo.pa7f3c912.domain.model.ConnectionPhase
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.delay
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.picospatialdemo.pa7f3c912.PANEL_WINDOW_ID
import com.example.picospatialdemo.pa7f3c912.PANEL_WINDOW_TAG
import com.example.picospatialdemo.pa7f3c912.ui.voice.components.MascotStage
import com.pico.spatial.ui.platform.containers.LocalSpatialNavigator

@Composable
fun MascotStageScreen(
    viewModel: VoiceViewModel,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val navigator = LocalSpatialNavigator.current
    val lifecycleOwner = LocalLifecycleOwner.current
    var listenAfterPermission by remember { mutableStateOf(false) }

    val permissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        viewModel.onEvent(Event.MicPermissionUpdated(granted))
        if (granted && listenAfterPermission) {
            listenAfterPermission = false
            viewModel.onEvent(Event.StartListeningClicked)
        } else {
            listenAfterPermission = false
        }
    }

    LaunchedEffect(Unit) {
        val granted = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        viewModel.onEvent(Event.MicPermissionUpdated(granted))
    }

    val view = LocalView.current
    val canSuggest = state.localAgent && state.phase == ConnectionPhase.CONNECTED &&
        !state.breakReminders && !state.isMuted
    LaunchedEffect(lifecycleOwner, view, canSuggest) {
        if (canSuggest) lifecycleOwner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            while (true) {
                delay(25 * 60_000L)
                // Keep call and interruption state on the headset. Unknown means skip.
                val available = runCatching {
                    view.hasWindowFocus() &&
                        context.getSystemService(NotificationManager::class.java)?.currentInterruptionFilter ==
                            NotificationManager.INTERRUPTION_FILTER_ALL &&
                        context.getSystemService(AudioManager::class.java)?.mode == AudioManager.MODE_NORMAL
                }.getOrDefault(false)
                if (available) viewModel.onEvent(Event.RestOpportunity)
            }
        }
    }

    LaunchedEffect(lifecycleOwner, state.breakReminders) {
        if (state.breakReminders) lifecycleOwner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            while (true) {
                delay(25 * 60_000L)
                viewModel.onEvent(Event.BreakDue)
            }
        }
    }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_DESTROY) {
                viewModel.onEvent(Event.DisconnectClicked)
                viewModel.onEvent(Event.PanelVisibilityChanged(false))
                navigator.closeWindowContainer(PANEL_WINDOW_ID, PANEL_WINDOW_TAG)
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    MascotStage(
        state = state,
        speechLevel = viewModel::speechLevel,
        vowel = viewModel::vowel,
        onMotion = { viewModel.reportMotion(state.role.id, it) },
        onModel = { viewModel.reportModel(state.role, state.outfit, it) },
        onViewpoint = { viewModel.onEvent(Event.ViewpointChanged(it)) },
        onReact = { viewModel.onEvent(Event.PlayMoves(listOf(it))) },
        onOfflineTap = { viewModel.onEvent(Event.OfflineTap(state.role)) },
        onStopPreview = { viewModel.onEvent(Event.StopMoves) },
        onSignature = { viewModel.onEvent(Event.PlaySignature) },
        onCycleSize = {
            val next = nextQuickCharacterHeight(state.characterHeightM)
            context.getSharedPreferences("voice", android.content.Context.MODE_PRIVATE)
                .edit()
                .putFloat("characterHeightM", clampCharacterHeight(next))
                .apply()
            viewModel.onEvent(Event.ChangeCharacterHeight(next))
        },
        modifier = modifier,
        onStartListening = {
            if (!state.hasMicPermission) {
                listenAfterPermission = true
                permissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
            } else {
                viewModel.onEvent(Event.StartListeningClicked)
            }
        },
        onTogglePanel = {
            if (state.isPanelOpen) {
                navigator.closeWindowContainer(PANEL_WINDOW_ID, PANEL_WINDOW_TAG)
                viewModel.onEvent(Event.PanelVisibilityChanged(false))
            } else {
                navigator.openWindowContainer(PANEL_WINDOW_ID, PANEL_WINDOW_TAG)
                viewModel.onEvent(Event.PanelVisibilityChanged(true))
            }
        },
        onExitApp = {
            viewModel.onEvent(Event.DisconnectClicked)
            viewModel.onEvent(Event.PanelVisibilityChanged(false))
            navigator.closeWindowContainer(PANEL_WINDOW_ID, PANEL_WINDOW_TAG)
            navigator.closeWindowContainer()
        },
    )
}
