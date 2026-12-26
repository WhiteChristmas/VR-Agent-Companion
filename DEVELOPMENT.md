# 开发手册

[开发任务书](TASKS.md) · [路线图](ROADMAP.md) · [协作方式](CONTRIBUTING.md) · [资源说明](ASSETS.md) · [安全边界](SECURITY.md)

## 从干净检出开始

使用 Windows 11、Git、uv、Python 3.11、Node.js 22、JDK 21、Android SDK Platform 35、.NET Framework 4.8 和 WebView2 Runtime。用 Android Studio 设置 SDK，或设置环境变量 `ANDROID_HOME` 和 `JAVA_HOME`。仓库提供 Gradle Wrapper。首次构建需访问 PyPI、npm、NuGet、Google Maven、Maven Central 和 PICO 的 Volcengine Maven 仓库。

在仓库根目录打开 PowerShell。未装头显、显卡或云密钥时也可以执行以下检查。

```powershell
node --test tools/project.test.mjs
uv run --project bridge --frozen --python 3.11 python -m unittest discover -s bridge -v
npm.cmd ci --prefix desktop --no-audit --no-fund
node --test desktop/cli.test.mjs
powershell -NoProfile -ExecutionPolicy Bypass -File desktop/build.ps1
.\gradlew.bat testDebugUnitTest assembleDebug
```

完整 Windows 构建会写入 `desktop/build`。若已有实例在运行，另用干净检出目录验证，避免替换正在使用的 DLL 和 EXE。只改 React 时可先运行 `npm.cmd --prefix desktop run build`。该命令只打包 JS 和 CSS，入口 HTML、图标和模型由完整构建复制。首次构建请使用完整脚本。已有缓存时可在 Gradle 命令后加 `--offline`。

## 运行与调试

1. 需要语音识别时运行 `uv run --project bridge python bridge/setup_models.py`。未安装时保留文字输入。
2. 首次配置可运行 `if (!(Test-Path bridge/.env)) { Copy-Item bridge/.env.example bridge/.env }`。离线调试写入 `NAIWA_MODE=local` 和 `NAIWA_TTS=off`。不要覆盖已有配置。Agent 模式可设置 Gemini 或兼容 Chat Completions 的模型服务。Live 模式单独处理语音。
3. 运行 `desktop/build/VRCompanion.exe`，在专用网络查看监听地址。不要同时启动 `start-vr-agent.cmd`。首次配对和局域网工具审批需要 Windows 控制中心。桌面隐藏至托盘后仍在运行。
4. 头显安装包位于 `app/build/outputs/apk/debug/app-debug.apk`。经用户同意后先用 `pico-cli device list` 确认目标，再执行 `pico-cli app install app/build/outputs/apk/debug/app-debug.apk --replace --device <设备ID>`。安装和启动分开验证。保持应用 ID 和签名，避免卸载用户数据。
5. 头显在连接设置中选择电脑或填入控制中心显示的地址。局域网填 IP 和端口或完整的 `wss://` 地址。首次连接或换到新地址时，在 Windows 核对头显配对码和指纹后确认。仅本地回环测试可用明文。调试用 ADB 端口与应用连接的 8765 端口用途不同。发现服务是 `_vrcompanion._tcp.local.`。排障依次检查电脑监听、同一局域网、地址、握手、语音服务及工具审批状态。

## 代码入口

| 场景 | 入口 | 修改后重点检查 |
| --- | --- | --- |
| 连接与双窗口 | [SpatialApplication](app/src/main/java/com/example/picospatialdemo/pa7f3c912/platform/SpatialApplication.kt)、[BridgeVoiceRepository](app/src/main/java/com/example/picospatialdemo/pa7f3c912/data/repository/BridgeVoiceRepository.kt)、[VoiceViewModel](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/VoiceViewModel.kt) | 两个窗口共享同一状态。旧连接回调不能覆盖新连接，断线重连不重复提交。 |
| 对话与工具 | [server.py](bridge/server.py)、[agent.py](bridge/agent.py)、[brain.py](bridge/brain.py) | 区分本地指令、AI 回复和工具结果。所有新工具通过统一审批入口。拒绝后停止该轮重试。 |
| CLI | [jobs.py](bridge/jobs.py)、[vr_console.py](bridge/vr_console.py)、[cli.mjs](desktop/cli.mjs) | 同一任务 ID 贯穿两端，断线恢复日志，停止后无重复执行。 |
| 语音 | [speech.py](bridge/speech.py)、[local_voice.py](bridge/local_voice.py)、[voice_worker.py](bridge/voice_worker.py) | 输入 16 kHz 单声道，输出 24 kHz PCM。打断时清理旧帧，测冷启动、热启动和打断恢复。 |
| 角色 | [Avatar.jsx](desktop/Avatar.jsx)、[AvatarPanel](app/src/main/java/com/example/picospatialdemo/pa7f3c912/ui/voice/components/AvatarPanel.kt)、[模型准备](tools/prepare_portraits.mjs) | 对齐角色 ID、朝向、动作和台词。VR UI 使用 SpatialUI 与 PicoTheme。禁止引入 Material。 |

## 语音与角色验证

CosyVoice 需 NVIDIA 环境及本地权重。先配置识别模型，再用 `uv run --project bridge python bridge/setup_voice.py cosy` 安装。用 `--check-only` 复验已安装引擎。设置 `NAIWA_TTS=cosy` 后启动时静默预热，设置 `NAIWA_KEEP_WARM=0` 可回到按需加载。预热会占用显存。桌面「对话」耗时截至第一包发送，不能等同于头显实际听到的时间。

原版角色可用 `uv run --project bridge python tools/animate_naiwa.py whale` 和同命令的 `dragon` 参数重建。非公开人物资源见[资源说明](ASSETS.md)。本地验收使用头显同名角色，在桌面逐个切换，放大检查脸部、衣摆和袜子有无错色，观察待机与挥手时袖口、手指和头发是否拉伸。对静态模型只检查画面、字幕和角色回应。检查完记录是否在真机验证过。

### 头显播放计时

头显收到 `audio_turn` 时开始计时。同一连接、同一 `turn_id` 最多发一次 `playback_ack`。当 `source=audio_track` 时，以下三个值都是相对轮次标记的累计毫秒数。

| 字段 | 采集时刻 |
| --- | --- |
| `receive_ms` | 收到首个 PCM 包 |
| `write_ms` | AudioTrack 成功写入包含首个有效采样的片段 |
| `play_delay_ms` | 首次观察到音轨播放位置经过该采样 |

只统计成功写入的单声道 PCM16 帧。预填静音计入位置，淡入处理后绝对值大于 180 的第一个采样作为起点。这个阈值可能受噪声影响。发现起点后约每 10 ms 查询播放位置，主线程繁忙时可能晚报。首包后超过 30 秒停止确认。打断、清空、连接替换或全程静音时不要用零值补样。

桌面进程事件只把 `playback` 加入阶段合计。`receiveMs` 和 `writeMs` 用来拆分等待时间。无来源的旧回执标为 `audioSource=legacy`，只能反映首包到达。阶段合计是估算值，不能替代用户说完到扬声器出声的实测。回归用例见 [PlaybackProbeTest](app/src/test/java/com/example/picospatialdemo/pa7f3c912/PlaybackProbeTest.kt) 和 [test_voice_bench.py](bridge/test_voice_bench.py)。

### 生成延迟报告

先用 `cd bridge` 和 `uv run python -m unittest -v test_voice_bench` 验证统计。离线套件使用文本输入和模拟播放数据，来源标为 `synthetic`，跳过语音识别的样本会显示空的识别统计。设备报告单独生成，每份文件只放一组相同设备、网络、角色和引擎配置的测量。

在本地准备 UTF-8 JSONL。每句先写一行 `sample` 标注，再放对应的桌面 `timing` 事件。连接断开时保留 `offline` 事件的类型和连接编号。仅摘取计时字段，去掉进程消息的 `@vr ` 前缀，用一致的代号替换连接编号。不要保存完整进程日志、对话、令牌或网络地址。以下数据只演示格式。

```jsonl
{"type":"sample","mode":"warm","sentence":1,"connectionId":"a","turnId":1}
{"type":"timing","connectionId":"a","turnId":1,"endpoint":200,"asr":120,"firstSentence":340,"synthesis":550,"send":5,"audioSource":"audio_track","receiveMs":8,"writeMs":20,"playback":65}
{"type":"offline","connectionId":"a"}
```

在仓库根目录运行 `python bridge/voice_bench.py "$env:TEMP/voice-run.jsonl"`。按 [固定句集](bridge/voice_bench.py) 以 1 到 20 编号，分别标注 `cold`、`warm`、`barge_in`。连接和轮次共同确定一次尝试。无播放字段的初步计时不结算，重复回执不重复计数。重连后更换连接代号。重复句子编号或重复登记同一轮会报错。

每组的成功数、未登记句数和各原因失败数之和应为 20。`missing_sentences` 列出未登记句子编号，`failed_sentences` 按句子编号列出断线、回执缺失、旧来源或无效计时。中位数与 P95 只使用成功样本，空组返回 `null`。只有热启动 20 句全部成功才判断是否达到 3 秒目标。模拟结果仅用于回归，设备阶段合计仍需与实际听感对照。

## 接口与数据边界

头显通过 WebSocket 发出 start、text、mute、character、cli_read 等消息。音频走二进制帧。PC 向头显返回 status、pet、transcript、tool 和按需 cli 事件。Windows 确认仅通过桌面子进程私有管道传回，不从头显接收审批决定。变更接口时同时检查当前和上一版客户端可否处理缺失字段，先补模拟事件测试。

排查问题时只共享已脱敏的错误类型、版本、相对耗时和最小复现。不要上传工作区路径、CLI 原文、语音样本、数据库或凭据。

### CosyVoice 角色参考音频

在本机 `bridge/models/voices/` 下放置有权使用的 WAV 和对应的 UTF-8 逐字稿，文件名见下表。重启桥接后首次使用某个角色时读取参考音频。不要提交录音、逐字稿或模型缓存。

| 角色 | WAV | 逐字稿 | 没有参考音频时 |
| --- | --- | --- | --- |
| 奶蛙 | `reference.wav` | `reference.txt` | 使用项目原有合成口头禅 |
| 大肥鱼 | `reference-whale.wav` | `reference-whale.txt` | Windows 本地语音与大肥鱼音色参数 |
| GPT 龙娘 | `reference-dragon.wav` | `reference-dragon.txt` | Windows 本地语音与龙娘音色参数 |

在 `bridge` 目录运行 `uv run --frozen python -m unittest test_character_voices test_local_voice` 可离线复核角色参数和进程通信。实际听感验收需要分别试听三角色的同一句话、口头禅和图片回答，并记录使用的引擎及是否回退。

## 角色动作能力

新头显在 `start` 和 `character` 中携带 `clips`，模型加载或回退后通过 `avatar_motion` 更新。仅传当前角色 ID 和可播放的动作名称。空数组表示不要发送动作，缺省字段兼容旧客户端。桥接只接收已知动作，忽略与当前角色不符的回报。桌面预览继续使用自身模型。

在头显测试时分别加载原版龙娘、静态龙娘和回退模型，核对表情、字幕、打断和任务状态。调试只用测试资源，不覆盖个人模型。

## 跨端验收

先核对[任务书](TASKS.md)的未通过项。只在独立检出、临时数据库和模拟设备上复现。下列命令在 `bridge` 目录执行，覆盖部分服务与组件，不需要真实音频或生产数据。

```powershell
uv run --frozen --python 3.11 python -m unittest -v test_release_gate_g1 test_pairing test_trusted_reconnect
uv run --frozen --python 3.11 python -m unittest -v test_memory_migration test_memory_share test_task_journal test_proactive test_auto_behavior
```

任务联调用 `uv run --frozen --python 3.11 python -m unittest -v test_release_gate_g1.ReleaseGateG1Tests.test_g1_approval_and_paired_task_recovery`。两台模拟头显使用同一回环地址和不同配对凭据。第一台发送文字请求，桌面命令处理器先拒绝一项，再批准另一项。检查第一条任务消息为 `awaiting_approval`，批准后才出现 `running`。执行中断开连接，第二台即使持有任务 ID 也不能接管、取消或读日志。原设备通过 `resume_session` 取回进度、控制台输出及最终结果。核对模拟执行器调用次数和临时任务库记录。用例不运行真实命令。

单独复现记忆隔离用 `uv run --frozen --python 3.11 python -m unittest -v test_release_gate_g1.ReleaseGateG1Tests.test_g1_paired_memory_through_desktop_and_headset_messages`。该用例通过本机 WSS 发送头显消息，调用桌面命令处理器，使用临时 SQLite 库和模拟模型。模型回显当前记忆和前几轮对话，便于检测撤销后从历史回复重新带入的内容。测试不操作桌面界面，不连接云端。

桥接每次请求模型前比较可见记忆。上一轮可见的条目消失时，清空该会话传给模型的短期对话历史，避免转述内容残留。只新增条目且旧条目仍可见时保留对话。此处理不会删除已显示的字幕，也无法撤回已经发送的请求。

本地助手连接先发送 `start`。首次配对使用 `pair_request` 和 `pair_status`，Windows 通过私有管道确认。头显在收到已连接状态并核验宿主后用 `resume_session` 恢复任务。连接成功只证明当前会话可用，另测断线后语音轮次重置和换地址。设备 ID、角色和工作区要在写入和读取两端一致。对照页面实际发出的消息检查数据，避免测试替页面补齐遗漏字段。
