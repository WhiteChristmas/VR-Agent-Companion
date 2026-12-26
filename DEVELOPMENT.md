# 开发手册

[路线图](ROADMAP.md) · [协作方式](CONTRIBUTING.md) · [资源说明](ASSETS.md) · [安全边界](SECURITY.md)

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
3. 运行 `desktop/build/VRCompanion.exe`，在专用网络查看监听地址。不要同时启动 `start-vr-agent.cmd`。控制台启动方式不提供局域网工具审批。桌面隐藏至托盘后仍在运行。
4. 头显安装包位于 `app/build/outputs/apk/debug/app-debug.apk`。经用户同意后先用 `pico-cli device list` 确认目标，再执行 `pico-cli app install app/build/outputs/apk/debug/app-debug.apk --replace --device <设备ID>`。安装和启动分开验证。保持应用 ID 和签名，避免卸载用户数据。
5. 头显在连接设置中选择电脑或填入控制中心显示的地址。调试用 ADB 端口与应用连接的 8765 端口用途不同。发现服务是 `_vrcompanion._tcp.local.`。排障依次检查电脑监听、同一局域网、地址、握手、语音服务及工具审批状态。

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

## 接口与数据边界

头显通过 WebSocket 发出 start、text、mute、character、cli_read 等消息。音频走二进制帧。PC 向头显返回 status、pet、transcript、tool 和按需 cli 事件。Windows 确认仅通过桌面子进程私有管道传回，不从头显接收审批决定。变更接口时同时检查当前和上一版客户端可否处理缺失字段，先补模拟事件测试。

排查问题时只共享已脱敏的错误类型、版本、相对耗时和最小复现。不要上传工作区路径、CLI 原文、语音样本、数据库或凭据。
