# VR Agent Companion — Project Guidance

## Overview
`VR Agent Companion` (VR 智能体伴侣) is a native PICO Spatial SDK (Android / Kotlin) client paired with a local Windows voice agent (`bridge/`) and a Windows tray control center (`desktop/`). **Naiwa (奶蛙)** is the default character. Keep product identity separate from character names, models and voice settings.

- **Current Version:** `5.3.0` (`versionCode = 34`, declared in [app/build.gradle.kts](app/build.gradle.kts))
- **Application ID / Package:** `com.example.picospatialdemo.pa7f3c912` *(temporary demo identity; change only intentionally, as changing `applicationId` alters app identity and local data continuity)*
- **PICO Spatial SDK BOM:** `com.pico.spatial:bom:6.3.4` (`compileSdk = 35`, `minSdk = 35`, `targetSdk = 35`, ABI `arm64-v8a`)
- **Container Shape:** `volumetric` transparent mascot (`DefaultWindowContainer`, `540x680x400` dp, `materialbackground=0`) + separate `planar` console (`NaiwaPanelWindow`, `760x620` dp)

## Collaboration
Read [ROADMAP.md](ROADMAP.md) and [TASKS.md](TASKS.md) before choosing the next item. Follow the numbered acceptance fixes before release checks. Record outcomes and unverified behavior in [CHANGELOG.md](CHANGELOG.md). See [DEVELOPMENT.md](DEVELOPMENT.md) for reproducible checks and [ASSETS.md](ASSETS.md) for local-only resources. The bundled original rigs use automatic motion. The optional whale portrait uses a dedicated rig. The optional dragon portrait is static. Never stage private builds or local portraits.

## Architecture

### PICO Spatial App (`app/`)
- [Main.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/Main.kt) — thin `mainApp(scope)` entry declaring `DefaultWindowContainer` (`MascotStageScreen`) and `WindowContainer("NaiwaPanelWindow")` (`VoicePanelScreen`).
- [SpatialApplication.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/platform/SpatialApplication.kt) & [LaunchActivity.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/platform/LaunchActivity.kt) — Spatial SDK entry points; `SpatialApplication` holds the shared `VoiceViewModel` across both windows.
- [VoiceAudioEngine.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/platform/VoiceAudioEngine.kt) & [SpeechEnvelope.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/platform/SpeechEnvelope.kt) — captures 16 kHz mono PCM (`AudioRecord` + `AcousticEchoCanceler`), plays 24 kHz mono PCM (`AudioTrack`) with instant flush on barge-in, and computes 20 ms playback energy envelopes for speech-driven jaw motion.
- [VoiceModels.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/domain/model/VoiceModels.kt) — domain models (`ConnectionPhase`, `SpeakerRole`, `TranscriptMessage`, `ToolActivity`, `VoiceBridgeEvent`, `PetMood`, console stream events).
- [VoiceAgentRepository.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/data/repository/VoiceAgentRepository.kt), [BridgeVoiceRepository.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/data/repository/BridgeVoiceRepository.kt) & [TaskRecovery.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/data/repository/TaskRecovery.kt) — OkHttp WebSocket bridge client with transport-loss reconnect and Codex task ID recovery without resubmission.
- `ui/voice/` — [MascotStageScreen.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/MascotStageScreen.kt), [VoicePanelScreen.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/VoicePanelScreen.kt), [VoiceViewModel.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/VoiceViewModel.kt), [VoiceUiState.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/VoiceUiState.kt), [PetBehavior.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/PetBehavior.kt), and [PetMove.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/PetMove.kt).
- `ui/voice/components/` — stateless SpatialUI components:
  - [AvatarPanel.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/AvatarPanel.kt), [StageInteraction.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/StageInteraction.kt), [PetMotion.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/PetMotion.kt) & [PlayPet.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/PlayPet.kt) — floating head subtitles, 3D avatar preferring local animated variants (`assets/naiwa-animated.glb` and `-1`..`-5` for outfits/mini studio) with `assets/naiwa-refined.glb` and `assets/naiwa.glb` fallback, offline `assets/naiwa-gaga.wav` / optional `assets/nailong-laugh.mp3`, volume-viewpoint following, bounded drag/hug/hover gestures, and the 3-button foot dock.
  - [ConnectionBar.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/ConnectionBar.kt), [ControlBar.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/ControlBar.kt) & [TranscriptPanel.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/TranscriptPanel.kt) — connection status, chat/task list, and input controls.
  - [MotionPanel.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/MotionPanel.kt) — role selection, automatic gestures, outfits, mini studio toggle, and optional stretch reminders.
  - [SpacePanel.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/SpacePanel.kt) — volume viewpoint status, opt-in photo picker, on-device 3-region lighting analysis, and explicit image-question send confirmation.
  - [ConsolePanel.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/ConsolePanel.kt) — on-demand headset Codex CLI viewer (formatted / raw JSONL / stderr streams, pause/follow, confirmed task cancellation).

### PC Bridge (`bridge/`)
- [bridge/server.py](bridge/server.py) — WebSocket server entrypoint supporting `NAIWA_MODE=agent` (default), `local`, and `live` (`gemini-4-live` with `NON_BLOCKING` tools).
- [bridge/runtime.py](bridge/runtime.py) & [bridge/agent.py](bridge/agent.py) — shared model runtime and per-headset `AgentSession` orchestration.
- [bridge/setup_voice.py](bridge/setup_voice.py), [bridge/local_voice.py](bridge/local_voice.py) and [bridge/voice_worker.py](bridge/voice_worker.py) — optional GPU speech setup, verification and worker for CosyVoice 3 and Qwen3-TTS. Keep weights and reference audio local in `bridge/models/voices/`.
- [bridge/brain.py](bridge/brain.py), [bridge/commands.py](bridge/commands.py), [bridge/voice_turns.py](bridge/voice_turns.py) & [bridge/speech.py](bridge/speech.py) — LLM routing (Gemini / Chat Completions), local gesture/memory/reminder commands, optional wake-word gating, sentence-prefetched TTS, and local SenseVoice + Silero VAD speech recognition (`bridge/setup_models.py`).
- [bridge/memory.py](bridge/memory.py) — workspace-scoped SQLite memory and next-connection reminders (`bridge/data/naiwa.sqlite3`).
- [bridge/workspace_tools.py](bridge/workspace_tools.py), [bridge/jobs.py](bridge/jobs.py) & [bridge/vr_console.py](bridge/vr_console.py) — PC workspace/command/Codex CLI (`codex exec --json --sandbox workspace-write`) execution, reconnectable job tracking, per-view console buffering, and cancellation.
- [bridge/desktop_host.py](bridge/desktop_host.py) & [bridge/extensions.py](bridge/extensions.py) — local IPC bridge for the Windows tray client and extension hooks.
- [bridge/console_fixture.py](bridge/console_fixture.py) — local loopback fixture for offline headset CLI instrumentation tests.

### Windows Control Center (`desktop/`) & Asset Tools (`tools/`)
- [desktop/Companion.cs](desktop/Companion.cs) & [desktop/build.ps1](desktop/build.ps1) — .NET Framework 4.8 + WebView2 tray host (`desktop/build/VRCompanion.exe`) managing the local bridge on port 8765.
- [desktop/src.jsx](desktop/src.jsx), [desktop/Avatar.jsx](desktop/Avatar.jsx), [desktop/Console.jsx](desktop/Console.jsx) & [desktop/cli.mjs](desktop/cli.mjs) — React + Three.js desktop UI with live transcripts, tasks, memory editor, 3D preview, and live Codex CLI monitor (formatted, raw JSONL, stderr).
- [tools/animate_naiwa.py](tools/animate_naiwa.py), [tools/naiwa_limbs.py](tools/naiwa_limbs.py) & [tools/companion_props.py](tools/companion_props.py) — builds the 6 animated GLB variants (`naiwa-animated.glb` and `-1`..`-5`) from `naiwa-refined.glb`.
- [tools/check_voice_commands.py](tools/check_voice_commands.py) & [tools/motion_fixture.py](tools/motion_fixture.py) — local voice-command regression script and synthetic audio emulator fixture.

## Mandatory UI Rule (SpatialUI Only)
- **All 2D UI in `app/` must be built with SpatialUI** (`com.pico.spatial.ui.design.*`) wrapped in `PicoTheme { ... }`.
- **Use theme roles** (`PicoTheme.colorScheme.*`, `PicoTheme.typography.*`) instead of hardcoded colors or text sizes.
- **Material / Material3 is forbidden**: do not import or depend on `androidx.compose.material`, `androidx.compose.material3`, `MaterialTheme`, or `Scaffold`.

## Build, Test, and Run
1. **PC Bridge (`bridge/`):**
   Copy [bridge/.env.example](bridge/.env.example) to `bridge/.env`, configure model credentials if using cloud modes, and download local ASR/VAD models once:
   ```powershell
   cd bridge
   uv run python setup_models.py
   ..\start-vr-agent.cmd
   ```
   Run all bridge unit tests:
   ```powershell
   cd bridge
   uv run python -m unittest -v
   ```

2. **Animated Character Assets (`tools/`, optional when `naiwa-refined.glb` is present):**
   ```powershell
   uv run --project bridge python tools/animate_naiwa.py
   ```

3. **Android / PICO Spatial App (`app/`):**
   ```powershell
   $env:JAVA_HOME = "C:\Users\xjcxh\.pico\primer-cli\jdk\jdk-21.0.13.1+2"
   .\gradlew.bat testDebugUnitTest assembleDebug
   ```
   Install and launch on device:
   ```powershell
   pico-cli app install app\build\outputs\apk\debug\app-debug.apk --replace
   pico-cli app launch com.example.picospatialdemo.pa7f3c912
   ```

4. **Windows Control Center (`desktop/`):**
   ```powershell
   powershell -ExecutionPolicy Bypass -File desktop\build.ps1
   node --test desktop\cli.test.mjs
   ```
