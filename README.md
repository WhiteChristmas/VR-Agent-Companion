<p align="center">
  <img src="docs/images/naiwa.png" width="120" alt="奶蛙戴着银黑色头显">
</p>
<h1 align="center">VR Agent Companion · VR 智能体伴侣</h1>
<p align="center">
  在 PICO 里和奶蛙聊天，让电脑上的 Codex 执行任务，随时查看进度。<br>
  Talk to Naiwa in VR and follow Codex tasks on your headset or Windows desktop.
</p>

<p align="center">
  <a href="#setup--run">🚀 安装</a> ·
  <a href="ROADMAP.md">路线图</a> · <a href="DEVELOPMENT.md">开发</a> · <a href="CONTRIBUTING.md">协作</a> · <a href="CHANGELOG.md">版本记录</a> · <a href="SECURITY.md">安全</a> ·
  <a href="#architecture">🧩 架构</a> ·
  <a href="#windows-control-center">🖥️ 电脑端</a> ·
  <a href="#voice-studio">🎙️ 语音工作室</a> ·
  <a href="#watching-codex">⌨️ Codex CLI</a> ·
  <a href="#character-gallery">🎨 角色图鉴</a>
</p>

![Windows 控制中心显示已连接的头显、奶蛙和正在运行的桌面测试](docs/images/overview.png)

*Windows control center · v4.3.1. Screenshots use demo addresses and simulated task events. The character previews use the optional [Naiwa model by gyz6666](https://github.com/gyz6666/naiwa-static-model).*

## Architecture

![PICO connects to the Windows agent over WebSocket. The desktop uses local IPC. The agent coordinates speech, models, SQLite memory and PC tools.](docs/images/architecture.svg)

The **PICO Space Pro** client renders the 3D companion and spatial controls in Kotlin with the PICO Spatial SDK and SpatialUI. The **Windows agent** manages speech, model requests, project memory and tools. The headset can connect in text mode before you grant microphone access.

> [!IMPORTANT]
> On the development branch, use a trusted private network and the default TLS connection. Pair the headset in the Windows control center and compare the code and fingerprint. PC tools still require separate approval. See [security boundaries](SECURITY.md) and the [acceptance report and open tasks](TASKS.md) before deploying.

The application ID is unchanged. Update both clients together. Legacy SQLite facts are not automatically assigned to paired devices. Keep the original database until migration is verified.

## Features

**5.3.0** adds optional local portraits of the whale maid and white dragon. The repository keeps the animated originals for installations without local portraits. See [asset credits and conditions](ASSETS.md) and [development instructions](DEVELOPMENT.md). A private build with optional assets must stay local.


**5.1.0** adds two original animated companions. Select DeepSeek 大肥鱼 or GPT 龙娘 in the headset 角色 panel. The choice persists locally and selects a per-session persona and signature in Agent mode. Windows follows headset selection and offers a separate preview in 角色. Character names do not switch model providers or the shared TTS voice. Outfits and offline voice clips remain specific to Naiwa.

Rebuild the new assets with `uv run --project bridge python tools/animate_naiwa.py whale` and repeat with `dragon`. Concept references [DeepSeek desktop pet](https://github.com/Alps-Link/deepseek-whale-Desktop-pet) and [GPT dragon pet](https://github.com/ThomasXu2026/GPT_dragon_girl_pet) informed the character choices. No third-party model or artwork was imported. Local tests cover clip names and persona switching. Headset fit and playback need on-device review.

| | Try it | What happens |
|---|---|---|
| 🎙️ Voice | Say **奶蛙，跳个舞** | Naiwa responds with a dance. Speak again to interrupt. |
| 🥽 Spatial controls | Open **角色** | Pick a companion. Gestures respond automatically to mood, tasks and interaction. |
| 💻 Codex | Open **任务 → 查看 CLI** | Follow commands, file changes and exit codes from the headset. |
| 🧠 Memory | Open **记忆** on Windows | Review saved facts and control whether the model can read them. |

<details>
<summary>Release notes and implementation details</summary>

- **Launcher artwork (4.3.1)** — Naiwa wears a logo-free headset inspired by PICO Space Pro. The Windows and PICO launcher images share the same artwork, with a matching foreground mask for the spatial launcher. Checked the packaged APK resources and Windows icon at 16 and 32 pixels. In-headset rendering remains unverified.
- **Windows and PICO (4.3.0)** — Both clients show the release number and matching Codex task states. The Windows build generates the app, window and tray icons from the PICO Naiwa launcher PNG. Headset CLI polling now skips unchanged views when another stream updates. Verified locally with unit tests, both builds and Windows icon extraction. Headset launch and live tray rendering were not tested.
- **Spoken replies (4.2.5)** — Agent mode keeps the full text in chat while speech skips fenced code, reads Markdown link labels and ends lengthy answers at a sentence or phrase boundary. Verified with mocked synthesis and offline tests. Live voice and headset listening quality were not tested for this change.
- **Floating 3D Mascot + Separate Console Window:** `DefaultWindowContainer` runs as a transparent `Volumetric` mascot stage (`540×680×400` dp, `materialbackground=0`) with floating head speech subtitles and a 3-button foot dock (`开始听指令` / `打开面板` / `退出`), while `NaiwaPanelWindow` (`760×620` dp `Planar`) opens separately on demand. Built entirely with `com.pico.spatial.ui.design.*` and `PicoTheme` (no Material/Material3).
- **Bidirectional Voice Streaming:** Captures `16 kHz` mono PCM (`AudioRecord` + `AcousticEchoCanceler`) and plays `24 kHz` mono PCM (`AudioTrack`) with instant flush on barge-in.
- **PC agent** — `runtime.py` shares model instances across connections. Each `AgentSession` owns its voice detector, last six exchanges and active tasks. The headset can connect for text before granting microphone access.
- **3D Avatar Panel** — Tap the idle mascot for “嘎嘎滴辣虾！” or say “说口头禅” or “跳个舞” in agent mode. The bundled `naiwa-gaga.wav` is synthesized speech with a custom pitch contour. The app can play it offline. With the optional laugh installed, offline taps alternate between performances after each clip ends.

</details>

## Windows control center

**5.2.0 · One-time tool approval**. Open the Windows control center from the tray when the headset shows 等待电脑确认. Check the source IP, workspace and full arguments, tick the review box, then choose 允许一次 or 拒绝. Each approval applies to one tool invocation, including any steps performed inside that Codex job or command. IP addresses are informational only. Pending requests expire after 60 seconds and are dropped on disconnect. An already authorized Codex job can finish offline.

All three bridge modes check file reads, directory listings, launches, commands, Codex and extensions. Local time remains available. The standalone console launcher has no approval UI, so it declines LAN tool calls and permits direct non-browser loopback tools only. Ordinary chat still works. Restart the desktop client to load both the new UI and bridge. Tests used simulated decisions, sockets and tools. No physical headset or live PC command was used for approval testing.


**5.0.5** tracks headset connections separately when their IP addresses match. A delayed disconnect from the old socket preserves the new connection, its avatar state and its running tasks. Tests simulated overlapping connections and repeated status events. Physical Wi-Fi reconnection was not tested.

<img align="right" src="docs/images/mini.png" width="168" alt="迷你窗口中的奶蛙和头显连接状态">

Choose **迷你窗口** to keep Naiwa above other windows. During a Codex task, click the progress caption to open the CLI. Select **控制台** to return to the full window.

Once the bridge environment and local avatar are set up, run `powershell -ExecutionPolicy Bypass -File desktop\build.ps1` from the repository root (Windows x64, Node/npm, .NET Framework 4.8 and WebView2 Runtime). Double-click `desktop\build\VRCompanion.exe` in place. Rebuild after replacing the character asset. The first build downloads a checksum-pinned WebView2 SDK and the dependencies in the npm lockfile.

Use this app or the console launcher, one at a time. The app starts its own bridge on port 8765 on the preferred Private IPv4 network. **Only use on a trusted LAN. PC actions require review in the Windows client. First-time pairing requires the Windows control center.** No desktop management port is opened. Closing the window hides it. Double-click the tray icon to restore it or right-click to quit and stop the service. Windows login startup is opt-in.

The desktop shows recent transcripts and tasks in RAM, including Codex jobs that outlive a headset connection. Stopping Codex does not undo earlier changes. Project memories use the same SQLite store as the headset. The model and voice fields apply to the current service session only. The always-on-top mini window and action previews run on this PC.

<br clear="all">

### Voice Studio

**5.0.1** waits for headset sessions to cancel active speech before closing the shared GPU worker. A simulated shutdown during synthesis covers delayed pipe closure and checks that no Windows fallback starts. Live headset shutdown was not tested.

Open **设置 → 语音工作室** in the Windows app in Agent or Local mode. **电脑试听** generates one fixed Chinese line and plays it on the PC. It never reads your chats or switches the headset voice. **应用** changes future replies for the current service session. Gemini still uses its own voice setting and has no paid preview button.

| Engine | How it speaks |
|---|---|
| Windows | Uses the installed system voice with the existing character effect. |
| Qwen3-TTS | Uses the 0.6B CustomVoice model with selectable presets. The bridge prepares the next sentence during playback. |
| CosyVoice 3 | Uses a local reference recording. Audio streams to the headset as the worker generates it. |

The two GPU engines are optional. On Windows x64 with a CUDA 12.8 compatible NVIDIA driver, Git and uv installed, run from the repository root. Install either engine by omitting the other name. Allow space for the weights, the isolated Python 3.11 environment and the package cache.

```powershell
uv run --project bridge python bridge/setup_models.py
uv run --project bridge python bridge/setup_voice.py qwen cosy
```

Use `--source modelscope` for the alternate model mirror. Both sources use the same pinned SHA-256 checks. The installer checks two silent synthesis runs per engine against the expected Chinese transcript using local SenseVoice and saves the second WAV under `bridge/models/voices/`. Restart the service after installation. To repeat the checks without downloads, add `--check-only`. The first run includes model loading. The displayed peak measures PyTorch allocations, excluding driver and other applications. Preview playback starts after the complete line is generated.

CosyVoice uses the bundled synthetic catchphrase as a short demo reference for Naiwa. To change it, place an authorized 16 kHz or higher WAV and its exact UTF-8 transcript in `bridge/models/voices/reference.wav` and `reference.txt`, then restart. For the whale and dragon, use matching `reference-whale.wav` / `reference-whale.txt` and `reference-dragon.wav` / `reference-dragon.txt` pairs. Without a pair, those characters use their Windows voice profiles. These files stay outside Git. The offline catchphrase button keeps its original recording. The speed control also changes pitch.

For a persistent selection set `NAIWA_TTS=qwen` or `NAIWA_TTS=cosy` in `bridge/.env`. The default remains unchanged. The bridge loads one GPU worker at a time. CosyVoice warms up silently at service startup and stays resident while selected. Set `NAIWA_KEEP_WARM=0` to restore on-demand loading and three-minute idle release. Interrupted audio is discarded while the worker finishes the request in isolation, with a ten-second drain limit. If synthesis fails before any local audio arrives, the bridge tries Windows speech. It never sends that text to a cloud TTS fallback. Preview failures are reported directly.

**5.1.1** starts speech on an eligible first sentence of a streamed Gemini conversation with CosyVoice. Task turns and other providers keep the full-answer path. Windows 对话 shows recognition, time to speech preparation (including tools), and synthesis to the first audio packet sent. This excludes microphone endpoint detection and headset playback. One offline GPU run measured 38.72 s for background warmup, 2.31 s and 2.09 s to first audio, then 4.41 s immediately after interruption with the same worker. Simulated model streams verified ordering. No cloud or headset latency was measured.

**5.0.0 local check** on one RTX 5070 Laptop GPU, using the same Chinese sample twice per engine. These measurements exclude the language model, network and headset playback. The first column includes worker startup. All four clips matched the expected text after local recognition and punctuation removal. Headset listening quality and resemblance to Naiwa still need a listening test.

| Engine | First audio, cold | First audio, warm | Warm total | Audio length, warm | Warm peak |
|---|---:|---:|---:|---:|---:|
| CosyVoice 3 | 35.97 s | 2.22 s | 4.39 s | 4.52 s | 4,955 MiB |
| Qwen3-TTS | 36.22 s | 11.56 s | 11.56 s | 5.04 s | 2,213 MiB |

### Watching Codex

**5.0.8** skips individual stdout or stderr lines above 8 MiB and shows a warning in the formatted console. Later lines still arrive. If an oversized stdout event leaves no subsequent final reply, the bridge reports a missing result instead of reusing an earlier answer. Tested locally with simulated CLI processes, including output without a final newline. No live Codex task or headset was used.

**5.0.7** keeps the tail of long command output and stderr in the headset console so a short exit message no longer displaces an entire error report. Raw JSONL still favors complete events. Verified locally with synthetic CLI events and repeated buffer overflows, without a live Codex job or headset.

**5.0.6** keeps running tasks visible by dropping inactive rows first at the 100-row Windows and 30-row headset limits. If every row is running, the oldest row is dropped. Windows also reserves log space for running sessions before retaining completed logs. Local tests use synthetic task histories and CLI output. No live Codex jobs or headset were used.

![Codex CLI 显示示例任务的 Git 状态、测试命令、五项测试结果和退出码](docs/images/cli.png)

*The example job from the overview has finished. The terminal shows both command results and the final CLI exit code.*

Open **Codex CLI** or click a Codex row in Tasks. The console follows the actual `codex exec --json` subprocess launched by this companion. It shows the delegated prompt, working directory, commands, command results, files, messages and process exit. An individual command can fail even when the CLI exits successfully. Use the session selector, expand button, filter, follow and copy controls, or switch to raw JSONL and stderr. Command output appears when Codex emits it, often at command completion.

This is a read-only process monitor with a stop control. It cannot attach to unrelated shells. Raw output can contain private data. Review it before sharing. The WebView holds up to 100 tasks, 20,000 lines or 32 Mi characters across sessions in memory, with an explicit notice when earlier output is removed. Restarting clears the in-memory console. Task summaries and evidence can persist in the local SQLite journal.

### Headset CLI (4.2.4)

**5.0.4** keeps a Codex task running if the connection drops while sending the mascot's working pose after the initial task ID send succeeds. If the ID send itself fails, the bridge skips execution. A successful send does not guarantee receipt by the headset. Tests used simulated socket failures and loopback recovery with a fake command. No real headset or live Codex execution was involved.

In Agent mode an explicit stop from the headset or desktop ends the current tool sequence. Both clients show **已停止** and retain the log. Earlier file changes remain in place. A stopped job is distinct from a command failure or a transport disconnect.

When the headset automatically reconnects to the same address it requests access to recent finished logs separately from running tasks. This keeps the original outcome and avoids repeat notifications. Clearing the feed, changing servers or disconnecting manually clears the finished IDs. If the PC has dropped a log, the headset retains the task summary.

Tap a Codex progress notice in chat to open that exact job. The selected session stays pinned when another job starts or finishes. Scroll back to pause following and choose **跟随最新** to resume. Floating notices use short activity labels for recognized test, build and Git commands. Inspect the CLI for the actual command and result.

Use the updated local Agent bridge and open **CLI** or **任务 → 查看 CLI** on the headset. The default view renders commands, output, file changes and exit codes. Switch to JSONL or stderr to request those streams. Only the selected view of that headset session's task is requested, over the paired connection (TLS by default). Use only a trusted private network. Pause following to inspect older lines. Stopping a task requires confirmation and does not undo file changes.

The bridge keeps the most recent 128 Ki characters per view per job, retaining up to 30 finished jobs for ten minutes. A transient reconnect can resume in-flight jobs. The desktop launch configuration and delegated input are excluded from the VR launch event. CLI output itself may echo sensitive content. Older servers and Live mode provide summaries only.

To test without calling a model, run `uv run --project bridge python bridge/console_fixture.py`, reverse TCP port 18766 on the emulator, and pass `-e console yes` to the MotionSmokeTest instrumentation command. The fixture accepts one local connection, simulates task output and checks the cancellation path.

## Setup & Run

### 4.2.0 · Find a computer on the LAN

Run `uv sync` in `bridge` after upgrading and restart the Windows client. When the bridge binds to a specific private IPv4 address it advertises `_vrcompanion._tcp` over mDNS. Disable this with `VR_DISCOVERY=0` in `bridge/.env`. Wildcard and loopback binds do not advertise.

**5.0.2** retries failed discovery registration on the same address and port after 2, 4, 8, 16 and 32 seconds, then every minute. Manual connections remain available during retries. If your PC changes IP address, restart the bridge to bind the new address. Tests simulated adapter recovery and shutdown during backoff. Physical Wi-Fi discovery was not tested.

While disconnected, open **连接设置** on the headset. Select the address matching the Windows dashboard, save it, then connect. The app only browses while the address editor is open. Discovery does not authenticate the computer. Use a trusted LAN and enter the address manually if multicast is filtered.

### 1. PC Bridge (`bridge/`)
For coding tasks, install [Codex CLI](https://developers.openai.com/codex/noninteractive/) on the bridge PC and run `codex login` under the same Windows account. Verify with `codex login status`. The bridge runs `codex exec --json --sandbox workspace-write` in the workspace, with a 180-second timeout.

1. Create `bridge/.env` if missing. Configure a model for general conversation. Download the verified ASR files once for microphone input.
   ```powershell
   cd bridge
   if (!(Test-Path .env)) { Copy-Item .env.example .env }
   uv run python setup_models.py
   ..\start-vr-agent.cmd
   ```
2. Run bridge unit tests:
   ```powershell
   cd bridge
   uv run python -m unittest -v
   ```

### 2. Android / PICO Spatial App (`app/`)
1. Set `JAVA_HOME` to JDK 21 and build/test:
   ```powershell
   .\gradlew.bat testDebugUnitTest assembleDebug
   ```
2. Install and launch on a connected PICO Space Pro:
   ```powershell
   pico-cli app install app\build\outputs\apk\debug\app-debug.apk --replace
   pico-cli app launch com.example.picospatialdemo.pa7f3c912
   ```

## Default character · 奶蛙 (Naiwa)

### Character gallery

| 原装 · Classic | 绒帽 · Beanie | 耳机 · Headphones |
|:---:|:---:|:---:|
| ![奶蛙原装模型](docs/images/look-0.png) | ![奶蛙戴绒帽站在迷你工作室里](docs/images/look-4.png) | ![奶蛙戴耳机站在迷你工作室里](docs/images/look-5.png) |

These are model renders. In **角色**, choose a look and toggle **迷你工作室** to add or remove the desk, plant and platform. See [Animated model](#animated-model) to build the local variants.

### V3.0 · User-selected spatial images

Open **空间** to see the current volume viewpoint, stage and an optional photo picker. No camera, continuous capture or eye-tracking permissions are requested. A selected picture is resized on the headset (maximum edge 1024 pixels), re-encoded as JPEG and analyzed locally for lighting across three regions. The preview is in memory only and is discarded when leaving the tab.

In agent mode with a configured image-capable Gemini or Chat Completions model, enter a question and review the destination before pressing **确认发送**. The image and question travel via the PC WebSocket to that model. Use a trusted network. Provider retention policies may apply. Image turns have no computer tools or long-term memory context. Replies appear in chat and use local speech if enabled. Local-only and Live sessions support the on-device preview only. Scene understanding is limited to the selected image and does not measure depth or map a room.

### V2.5 · Outfits and studio

Rebuild the local GLB with the command below before packaging. In **角色**, switch between 原装, 绒帽 and 耳机. Toggle 迷你工作室 independently to add a platform, plant and coding desk. Headwear follows the head. The room stays grounded during jumps. Choices are stored on the headset.

### V2.4 · Memory controls and optional reminders

In local or agent mode, “暂停记忆” suppresses private facts and incoming summaries for the current workspace, device and character. Revoke outgoing shares separately. “查看记忆” still shows local notes. “恢复记忆” enables sharing again and “记忆状态” reports the setting. This cannot retract previous model requests. Clearing memory also clears the pending reminder, preserving your sharing preference.

“下次提醒我继续修改动作” stores a single project reminder locally, replacing any previous reminder. The next connection to that project consumes it as a system message. Use “查看下次提醒” or “取消下次提醒” to manage it. Reminders are never treated as executable instructions.

In Agent and local modes, the Windows setting **允许低频主动提醒** enables an optional text-only break suggestion. It defaults to off. Every 25 minutes of foreground use, the headset checks availability locally. Only an availability signal is sent, without call details. The bridge permits at most one suggestion per workspace per rest day (04:00 local time to the next 04:00). Say or type “先别打扰” to pause suggestions for one hour. Explicit reminders are independent.

Enabling the headset stretch reminder suppresses the PC suggestion. The motion tab offers an optional silent stretch reminder after every 25 minutes of uninterrupted foreground use. It skips busy periods. Disabling it immediately stops an active reminder.

### V2.3 · Spatial interaction

The mascot stage turns to the front, right, back or left using the PICO volume viewpoint. This uses no biometric eye tracking. Drag within the volume to reposition the character and double-tap to center it. Long-press for a hug. On devices providing pointer hover events, hovering for 2.2 seconds triggers a wink once. Quiet mode disables the spontaneous wink. Voice and active performances take priority.

### V2.2 · Codex task recovery

During a temporary transport loss, an already running Codex job continues on the same bridge process within its original 180-second timeout. On reconnect the app asks for updates by task ID. It never resends the instruction. The task panel displays actual command, file-change and reply events. The bridge keeps up to 30 final summaries in memory for ten minutes. Restarting the bridge clears the live recovery cache. The separate task journal does not restore a live CLI stream. Task IDs stay in the running app and are cleared on explicit disconnect or a change of computer. A deliberate stop cancels still-attached work. Other tools are not resumed.

### V2.1 · Voice turns

For agent and local modes, optionally set `NAIWA_WAKE_WORD=奶蛙奶蛙` in `bridge/.env` and restart the bridge. Say “奶蛙奶蛙，挥手” or say the wake phrase alone, then finish one command within ten seconds. Muting cancels the waiting window. Text input bypasses the gate. Leave it blank for immediate voice interruption.

While listening, audio still travels to the PC for local speech recognition. With the gate enabled, unaddressed speech is discarded before transcripts, model calls and tools. Interruption waits for recognition. The wake phrase does not authenticate the speaker.

Long responses are split at sentence boundaries after the language model finishes. During playback the next segment is synthesized in advance. This can make up to four TTS requests for a long reply. Local replies stay local. Comforting and celebratory lines use different pitch and pacing.

### V2.0 · Reactive behavior

The headset reacts locally to short phrases such as “你真可爱”, “今天好累” and “我成功了”. Codex completion and failure events also affect the next reaction. The current feeling appears in the motion panel and clears after one minute, on disconnect or when history is cleared. No new profile data is stored.

Listening, explicit gestures and speech take priority. While speaking, a single introductory gesture can run alongside audio-driven jaw movement. Quiet mode suppresses automatic emotional gestures. After two uninterrupted minutes of idling, the mascot starts looking around more quietly. After six minutes it occasionally dozes and stretches. These silent actions never start a model request.

### Animated model

With `app/src/main/assets/naiwa-refined.glb` present, run `uv run --project bridge python tools/animate_naiwa.py` at the repository root before assembling the APK. This generates six local-only models (`naiwa-animated.glb` and variants `-1` to `-5`) with 20 joints, 41 body animations and a jaw track. Each contains the visible accessories for one outfit. Variants 3–5 include the mini studio. The generator replaces the fused arm and torso band with a continuous belly and independently moving upper arms, forearms and hands. The app prefers this file and falls back to the existing static assets if loading or playback fails. Keep the source model's usage terms when sharing any build.

The character chooses gestures automatically during conversation, idle time and task progress. There is no gesture picker or choreography editor.

Choose **安静** for breathing and glances, **自然** for occasional movement, or **活泼** for more frequent gestures. These preferences and the sequence are stored on the headset. For regular spoken replies the app measures the PCM energy in 20 ms windows at the AudioTrack playback position. The jaw layer follows loudness and pauses. It does not identify phonemes.

Try “挥挥手”, “举起双手”, “鼓掌”, “抱抱我”, “敬个礼”, “学小鸟”, “挠挠头”, “打个喷嚏”, “跳机械舞” or “跳迪斯科”. Chain exact cues with “先…再…最后…”, e.g. “先挥手，再鼓掌两次，最后鞠躬” or “先敬礼，然后跳个舞，最后说口头禅”. Individual steps support one to five repetitions, up to 12 total. Unrecognized requests follow the usual chat path.

In agent or local mode, say “奶蛙，表演一套动作” or type `/show` to see eight gestures. Speak again to interrupt. Single requests include “眨个眼”, “点点头”, “摇摇头”, “伸个懒腰”, “打个盹”, “鞠个躬”, “原地踏步”, “踢踢腿”, “跺跺脚”, “跳一下”, “拍肚皮”, “搓搓手”, “扭扭腰”, “看看周围”, “装惊讶”, “笑一个” and “庆祝一下”. These gestures use captions and do not require a cloud model.

### Voice regression tests

On Windows with Chinese SAPI and the local ASR models installed, run `uv run --project bridge python tools/check_voice_commands.py`. This generates speech for each action, sends the PCM through Silero and SenseVoice, and checks the parsed action IDs. It includes compound cues and requests that should not trigger gestures. It never records the microphone. Results may vary with the installed voice. Use “缩成一团” for the shrinking motion because “缩一下” can be transcribed as “说一下”.

### Emulator regression tests

Build the animated asset first, then run `gradlew.bat testDebugUnitTest assembleDebug assembleDebugAndroidTest`. With a running emulator and both APKs installed, this command checks the shipped clip durations and exercises every step in the shared view model.

```powershell
adb -s emulator-5554 shell am instrument -w -e allMoves yes -e class com.example.picospatialdemo.pa7f3c912.MotionSmokeTest com.example.picospatialdemo.pa7f3c912.test/androidx.test.runner.AndroidJUnitRunner
adb -s emulator-5554 logcat -d -s NaiwaRig:I MotionTiming:I
```

For a separate audio check, start `uv run --project bridge python tools/motion_fixture.py`, run `adb -s emulator-5554 reverse tcp:18765 tcp:18765` and replace `-e allMoves yes` with `-e fixture yes`. The fixture sends synthetic audio on loopback without enabling microphone capture or invoking any PC tools. Remove the mapping afterwards with `adb -s emulator-5554 reverse --remove tcp:18765`.

### Bridge modes

| NAIWA_MODE | Behavior |
| --- | --- |
| `agent` (default) | Local SenseVoice + Silero, Gemini or a Chat Completions endpoint, SQLite and registered tools. With no configured model, local commands still work. |
| `local` | Ignores cloud credentials and model URLs. Local commands only, with Windows speech or `NAIWA_TTS=off`. |
| `live` | Optional Gemini Live session. Requires a Gemini key and bypasses the local command and memory pipeline. |

Try “现在几点了”, “任务进度”, “记住我喜欢简短回答”, “查看记忆”, “忘掉我喜欢简短回答” or “清空记忆”. Local commands use Windows speech when enabled. Only tracked Codex jobs can resume across connections. Interrupting a response leaves running tasks active while connected.

Explicit notes persist in `bridge/data/naiwa.sqlite3` (20 per workspace). Ordinary model requests include these notes and recent conversation, so the configured model provider receives them. Memory commands themselves stay local. General replies default to Puck. Windows fallback speech uses Praat for pitch and formant shaping. Set `NAIWA_VOICE` or `NAIWA_TTS` in `bridge/.env`, restart and reconnect.

The bundled `naiwa.glb` is a procedural fallback based on the supplied reference. For the full local experience, place the following optional files in `app/src/main/assets/` before building. Git ignores these files. They will be included in local APKs, so check the terms before distributing a build.

- [naiwa-refined.glb](https://github.com/gyz6666/naiwa-static-model/blob/ba57643fd21eb52de1d7fc0181717d5c833ad0ed/naiwa-refined.glb) by gyz6666 takes priority over the fallback. The [model terms](https://github.com/gyz6666/naiwa-static-model/blob/ba57643fd21eb52de1d7fc0181717d5c833ad0ed/LICENSE.md) restrict use to learning, practice and non-commercial purposes.
- [nailong-laugh.mp3](https://github.com/Lurek-st/codex-pet-naiwa-enhanced/blob/5dd3910c126a2adbffcf4aaa578fb1ff97efee54/assets/audio/nailong-laugh.mp3) from [Lurek-st's enhanced pet](https://github.com/Lurek-st/codex-pet-naiwa-enhanced#credits--致谢) enables a short laugh. Tap the avatar when disconnected or muted and idle. Tap again to stop. Third-party audio may have separate terms.

## Connecting on Windows

**5.0.10** keeps the original headset draft and shows “未发出” if the socket rejects the message. Reconnect and press “重试” to send it manually. The app clears the draft when the local socket queues the message, which does not confirm PC delivery. Tested with simulated send failures and reconnections, without a physical headset.

**5.0.9** sets a six-second read timeout while waiting for the WebSocket handshake. A port that accepts TCP and stays silent now triggers the existing retry schedule. The timeout does not limit idle time after the upgrade. Tested against a silent local TCP listener and virtual-clock retry tests, without a headset or physical Wi-Fi outage.
After configuring `bridge/.env`, double-click `start-vr-agent.cmd` on a trusted private network and keep the window open. Check that the address in the headset settings matches the address printed in the console. Close the window to stop the bridge. The bridge exposes PC tools to clients that can reach its port. Do not expose it on public networks.

**5.0.3** shows a retry countdown in the headset. Initial connection failures get three retries with delays of 1, 3 and 6 seconds. Once connected, a dropped session gets four additional retries after 10, 15, 20 and 30 seconds. A successful connection resets the delays. Disconnect manually to cancel. Virtual-clock tests cover the retry limits, countdown and cancellation. Wi-Fi outages on a physical headset were not tested.

The bridge separately retries voice sessions, using a Gemini checkpoint when available. A voice outage leaves PC task updates active. A lost PC connection marks unfinished results as unknown until a recovery update arrives. Requests are never automatically replayed.
