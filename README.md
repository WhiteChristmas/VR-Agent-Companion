<p align="center">
  <img src="docs/images/naiwa.png" width="112" alt="Naiwa wearing a silver-and-black headset">
</p>
<h1 align="center">Space Agent Companion</h1>
<p align="center">
  Talk to your 3D companion in PICO VR and supervise Codex tasks from your headset or Windows desktop.
</p>

<p align="center">
  <a href="#quick-start">🚀 Quick Start</a> ·
  <a href="#features">✨ Features</a> ·
  <a href="#architecture">🧩 Architecture</a> ·
  <a href="#windows-control-center">🖥️ Desktop App</a> ·
  <a href="#watching-codex">⌨️ Codex CLI</a> ·
  <a href="#voice-studio">🎙️ Voice Studio</a> ·
  <a href="#character-gallery">🎨 Characters</a>
</p>
<p align="center">
  <a href="ROADMAP.md">Roadmap</a> ·
  <a href="TASKS.md">Tasks</a> ·
  <a href="DEVELOPMENT.md">Development</a> ·
  <a href="docs/USABILITY.md">Usability Review</a> ·
  <a href="CONTRIBUTING.md">Contributing</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="SECURITY.md">Security</a> ·
  <a href="ASSETS.md">Assets</a> ·
  <a href="https://github.com/WhiteChristmas/Space-Agent-Companion-Models">3D Model Library</a>
</p>

> **6.1.0 · Voice update** (`versionCode 36`). Update the Windows bridge and headset together for faster local CosyVoice replies. The [release channels](ROADMAP.md#channels) use different commits under the same version number. See the [application roadmap](ROADMAP.md#app-next), [character milestones](ROADMAP.md#character-next) and [next tasks](TASKS.md#next-work).

![Space Agent Companion 6.0.0 Windows Control Center preview showing a connected headset, next-step guidance, TLS address and fingerprint, live Codex task, and service components](docs/images/overview-6.png)

*6.0.0 UI showcase rendered with the smooth local animated Naiwa model and RFC-5737 documentation addresses (`192.0.2.10` / `192.0.2.20`). No optional third-party portraits, personal paths, or real task logs are included. Public release builds use the repository's original models — see [ASSETS.md](ASSETS.md).*

<a id="features"></a>
## Features

| Area | Summary |
| --- | --- |
| 🥽 **Spatial Dual Windows** | Transparent `Volumetric` mascot stage (`540×680×400` dp with floating head subtitles and 3-button foot dock) plus a separate `Planar` console (`760×620` dp), built entirely with SpatialUI and `PicoTheme`. |
| 🎙️ **Bidirectional Voice & Barge-In** | `16 kHz` capture (with AEC) and `24 kHz` playback with instant flush on barge-in, per-connection audio turn isolation across reconnects, and independent voice profiles per character. |
| 🔐 **Pairing & One-Time Approval** | Default TLS 1.2+ (`wss://`) on LAN, 6-digit pairing code and host certificate fingerprint verification (Windows DPAPI / Android Keystore), plus per-invocation approval for every PC tool call. |
| 💻 **Codex CLI Monitoring & Recovery** | Unified read-only detection across `CODEX_PATH`, `PATH`, Microsoft Store `OpenAI.Codex_*` packages, and global `npm`; live formatted, raw JSONL, and `stderr` views; reconnect recovery by task ID and restart-safe SQLite journaling with zero automatic replays. |
| 🧠 **Isolated Memory & Proactive Limits** | Memories isolated by workspace × paired device × character; explicit sanitized preview before cross-character sharing with instant revocation; pausing hides both private facts and received shares; proactive nudges default to off with quiet hours and daily caps. |
| 🎭 **Automatic Gestures & Spatial Photos** | Non-repeating automatic gestures driven by tone, activity, and task outcomes; static models retain mood and subtitle feedback; opt-in gallery image analysis runs on-device without camera permissions. |

> [!IMPORTANT]
> Run this service only on a trusted private LAN. First-time pairing and PC tool approvals must happen in the Windows Control Center. Legacy anonymous SQLite memories are never auto-assigned to paired headsets — keep a backup before migrating. See [SECURITY.md](SECURITY.md) and [TASKS.md](TASKS.md).

<a id="architecture"></a>
## Architecture

![PICO connects to the Windows agent over WebSocket. The desktop uses local IPC. The agent coordinates speech, models, SQLite memory and PC tools.](docs/images/architecture.svg)

- **PICO Headset App (`app/`)** — Kotlin + PICO Spatial SDK / SpatialUI. Renders the 3D companion, handles bidirectional PCM audio, pins TLS host fingerprints, stores pairing credentials in Android Keystore, and streams Codex CLI logs on demand.
- **PC Bridge (`bridge/`)** — Python 3.11 WebSocket server (`wss://` by default). Coordinates SenseVoice/Silero VAD, LLM routing, character voice synthesis, scoped SQLite memory, restart-safe task journaling, and approval-gated workspace tools.
- **Windows Control Center (`desktop/`)** — .NET Framework 4.8 + WebView2 tray host with a React + Three.js UI. Communicates with the bridge over a private process pipe for pairing, tool approvals, Codex detection, memory management, and live CLI inspection.

<a id="quick-start"></a>
<a id="setup--run"></a>
## Quick Start

### 1. Prepare and Launch the Desktop Side

Install `uv`, Python 3.11, Node.js 22, and (optionally) the local ASR/VAD models:

```powershell
cd bridge
if (!(Test-Path .env)) { Copy-Item .env.example .env }
uv run python setup_models.py
```

Build and start the **Windows Control Center** (recommended — includes pairing and tool approval UI):

```powershell
powershell -ExecutionPolicy Bypass -File desktop\build.ps1
.\desktop\build\VRCompanion.exe
```

> By default the bridge listens on port `8765` on your preferred private IPv4 interface and advertises `_vrcompanion._tcp.local.` over mDNS (`VR_DISCOVERY=0` disables discovery). Run either the Windows app or `start-vr-agent.cmd`, never both — the headless CLI launcher declines LAN tool calls.

### 2. Build and Install the PICO Spatial App

With JDK 21 configured as `JAVA_HOME`:

```powershell
.\gradlew.bat testDebugUnitTest assembleDebug
pico-cli app install app\build\outputs\apk\debug\app-debug.apk --replace
pico-cli app launch com.example.picospatialdemo.pa7f3c912
```

### 3. First Connection and Self-Check

1. Put the headset and PC on the same trusted LAN. In the headset connection settings, pick the discovered computer or enter the `wss://` address shown on the desktop overview.
2. On first connect, confirm the **6-digit pairing code** and **host fingerprint** in the top Windows card.
3. **Connectivity self-check**: ask `现在几点了？` (checks local time tool only — does not create a Codex job).
4. **Codex check**: verify **设置 → Codex CLI** shows an available version, then try a read-only prompt such as `只读 README，概括项目用途，不修改文件`. Approve it in the top Windows card and follow output in **Codex CLI**.

> See [DEVELOPMENT.md](DEVELOPMENT.md) for clean-checkout verification, the PICO 6.3.1 dual-GPU emulator workaround (AMD iGPU Vulkan manifest), Codex troubleshooting, and headset acceptance checklists.

<a id="windows-control-center"></a>
## Windows Control Center

<img align="right" src="docs/images/mini.png" width="160" alt="Mini always-on-top window showing Naiwa and connected status">

- **Single clear next step**: The overview translates service and device state into one actionable prompt — stopped, starting, loopback preview warning, pending pairing code, waiting for headset, pending tool approval, or connected.
- **One-time tool approval**: Every file read, directory listing, command, app launch, extension, and Codex job waits for review of source device, workspace, and full arguments. Pending requests expire after 60 seconds or on disconnect.
- **Read-only Codex CLI detection**: Resolves `CODEX_PATH`, `PATH`, Microsoft Store `OpenAI.Codex_*` trusted CLI subpaths (`app/resources/codex.exe`, `resources/codex.exe`, `bin/codex.exe`), and global `npm`. Validates exit code `0` and semantic version via `--version` only; invalid explicit `CODEX_PATH` fails clearly instead of silently falling back.
- **Preview vs. headset separation**: Switching characters in **角色** changes only the local desktop preview — never the headset's active role, voice, or memory. Open **迷你窗口** for an always-on-top companion view.
- **Bounded proactive companion**: In **设置 → 主动陪伴边界**, reminders default to off with configurable cross-midnight quiet hours, daily caps, and 30-minute / 1-hour snooze. Suppressed during focus, DND, calls, active turns, or after dismissal.

<br clear="all">

<a id="watching-codex"></a>
## Watching Codex

![Codex CLI showing git status, test command, five passing tests, and exit code for a sample job](docs/images/cli.png)

*Select a Codex task from Overview or Tasks, or switch to **Codex CLI** to inspect the running subprocess.*

- **Three stream views**: Formatted events (commands, file changes, exit codes), raw JSONL, and `stderr`, with filtering, copy, and pause/follow controls. Individual lines over 8 MiB are skipped with an explicit notice.
- **Explainable task states**: Consistent labels across `awaiting_approval`, `running`, `cancelling`, `cancelled`, `denied`, `expired`, `error`, `unknown`, and `unverifiable`. Clicking stop enters `cancelling` until the bridge confirms termination.
- **Reconnect & restart safety**: Active Codex jobs survive brief disconnects inside the same bridge process and reattach by task ID after host identity verification — never re-sending instructions. After a restart, unverifiable jobs keep their last evidence and require fresh approval before continuing.
- **Offline fixture**: Test console streaming and cancellation without a live model or Codex binary using `uv run --project bridge python bridge/console_fixture.py` (see [DEVELOPMENT.md](DEVELOPMENT.md#pico-emulator-trial)).

<a id="voice-studio"></a>
## Voice Studio

Open **设置 → 语音工作室** in Agent or Local mode to audition and switch synthesis engines for the current service session.

| Engine | Description |
| --- | --- |
| **Windows** | System voice shaped with per-character pitch and formant parameters; no GPU required. |
| **Qwen3-TTS** | 0.6B CustomVoice model with selectable presets; prefetches the next sentence during playback. |
| **CosyVoice 3** | Streams audio from a local reference recording with silent startup warmup (`NAIWA_KEEP_WARM=0` restores on-demand loading). |

Install the optional GPU engines on Windows x64 with a CUDA 12.8-compatible NVIDIA GPU:

```powershell
uv run --project bridge python bridge/setup_models.py
uv run --project bridge python bridge/setup_voice.py qwen cosy
```

Pass `--source modelscope` to use the alternate mirror, or `--check-only` to verify without downloading.

Per-character reference files live under git-ignored `bridge/models/voices/`:

| Character | WAV | Transcript | Fallback when missing |
| --- | --- | --- | --- |
| Naiwa | `reference.wav` | `reference.txt` | Bundled synthetic catchphrase |
| DeepSeek 大肥鱼 | `reference-whale.wav` | `reference-whale.txt` | Windows whale voice profile |
| GPT 龙娘 | `reference-dragon.wav` | `reference-dragon.txt` | Windows dragon voice profile |

Reference measurements (RTX 5070 Laptop GPU, single local Chinese sentence; excludes LLM, network, and headset playback):

| Engine | Cold first audio | Warm first audio | Warm total | Audio length | Peak VRAM |
| --- | ---: | ---: | ---: | ---: | ---: |
| CosyVoice 3 | 35.97 s | 2.22 s | 4.39 s | 4.52 s | 4,955 MiB |
| Qwen3-TTS | 36.22 s | 11.56 s | 11.56 s | 5.04 s | 2,213 MiB |

> See [DEVELOPMENT.md](DEVELOPMENT.md#生成延迟报告) for the 20-sentence end-to-end headset benchmark (cold, warm, and barge-in).

<a id="character-gallery"></a>
## Character Gallery & Spatial Experience

[![From left to right, animated Naiwa in headphones, Mingyue in her V55 outfit and the white dragon](https://raw.githubusercontent.com/WhiteChristmas/Space-Agent-Companion-Models/models-pack-02/images/companions.png)](https://github.com/WhiteChristmas/Space-Agent-Companion-Models)

[Browse the model library](https://github.com/WhiteChristmas/Space-Agent-Companion-Models) · [White dragon and Naiwa ZIP](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/download/models-pack-02/companion-models-02.zip) · [V55, V56 and originals](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/tag/models-v56) · [Credits and terms](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/blob/models-pack-02/CREDITS.md)

| Character | Available models | Preview |
| --- | --- | --- |
| 奶蛙 · Naiwa | [Animated classic](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/download/models-pack-02/naiwa-animated.glb) · [Headphones](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/download/models-pack-02/naiwa-animated-2.glb) · [Static GLB](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/download/models-v56/naiwa.glb) | [All six animated variants](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/tree/main/naiwa) |
| 大肥鱼 · Mingyue | [V55 animated GLB](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/download/models-v56/whale-v55-animated.glb) · [V56 Blender study](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/download/models-v56/whale-v56-fitting.blend) | [Outfit views and rig guide](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/tree/main/whale) |
| 龙娘 · Dragon | White dragon for [PICO](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/download/models-pack-02/dragon-portrait.glb) or [desktop](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/download/models-pack-02/dragon-desktop.glb) · [Teal dragon](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/download/models-v56/dragon.glb) | [Three views and build instructions](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/tree/main/dragon) |

The gallery shows the downloadable models at different scales. The dressed whale in the center is V55. V56 is a separate fitting study for editing body proportions and foot motion. These downloads leave the app's bundled models unchanged.

Mingyue was created by 上善无形, with maid design by ZipZipPipe and a [3D model by ニケ (Nike)](https://github.com/tegnike/deepseek-chan-vrm). Space Agent Companion adapted the mesh, materials, rig and animations under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).

The animated Naiwa variants build on [gyz6666's refined model](https://github.com/gyz6666/naiwa-static-model). The white dragon uses ZipZipPipe's design and [AI Girls 3D's Tripo model](https://github.com/dora2114/ai-girls-3d/blob/main/NOTICE.md). See [ASSETS.md](ASSETS.md#model-library) for each character's terms.

### Optional Naiwa looks

| Classic | Beanie | Headphones |
| :---: | :---: | :---: |
| ![Naiwa classic model](docs/images/look-0.png) | ![Naiwa wearing a beanie inside the mini studio](docs/images/look-4.png) | ![Naiwa wearing headphones inside the mini studio](docs/images/look-5.png) |

- **Three companions** include **奶蛙 (Naiwa)**, **DeepSeek 大肥鱼** and **GPT 龙娘**. The optional local Naiwa model adds three looks and a mini studio. Rebuild the original animated whale or dragon with `uv run --project bridge python tools/animate_naiwa.py whale` or `uv run --project bridge python tools/animate_naiwa.py dragon`.
- **Automatic gestures** follow conversational tone, activity and task outcomes. Interrupting brings the character back to listening. Static models keep mood and subtitle feedback.
- **Spatial interaction & photos**: Turns toward the PICO volume viewpoint without eye tracking, supports bounded drag, double-tap recenter, and long-press hug. **空间** lets you pick a gallery image for on-device 3-region lighting analysis (no camera permission) and asks for confirmation before sending to a vision-capable model.
- **Useful voice & text commands**: `挥挥手`, `跳个舞`, `先敬礼，然后鼓掌两次，最后鞠躬`, `查看记忆`, `暂停记忆`, `下次提醒我…`, `先别打扰` (snoozes proactive nudges for 1 hour). Optional local wake word: `NAIWA_WAKE_WORD=奶蛙奶蛙`.

## Bridge Modes & Verification

| `NAIWA_MODE` | Behavior |
| --- | --- |
| `agent` (default) | SenseVoice + Silero VAD, Gemini or Chat Completions LLM, scoped SQLite memory, and approval-gated tools. Local commands still work without a configured model. |
| `local` | Ignores cloud keys and URLs; local commands only with Windows TTS or `NAIWA_TTS=off`. |
| `live` | Optional Gemini Live transport (requires a Gemini key; bypasses local command and memory pipeline). |

```powershell
# Repository consistency and private-asset guard
node --test tools/project.test.mjs
# Bridge unit tests
uv run --project bridge --frozen --python 3.11 python -m unittest discover -s bridge -q
# Desktop unit tests and UI bundle
node --test desktop/cli.test.mjs
npm.cmd --prefix desktop run build
# Android unit tests and debug APK
.\gradlew.bat testDebugUnitTest assembleDebug
```

See [DEVELOPMENT.md](DEVELOPMENT.md) for full clean-checkout build output checks, [CHANGELOG.md](CHANGELOG.md) for release history, and [CONTRIBUTING.md](CONTRIBUTING.md) before opening a PR.
