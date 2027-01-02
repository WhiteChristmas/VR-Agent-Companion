# 开发手册

[开发任务书](TASKS.md) · [路线图](ROADMAP.md) · [协作方式](CONTRIBUTING.md) · [资源说明](ASSETS.md) · [安全边界](SECURITY.md)

## 角色美术

使用 Blender 编辑角色母版。首次迁移、分版建档、三视图和候选导出见[角色制作手册](CHARACTER_ART.md)。不要把唯一的手工修改保存在可清理的构建目录中。

## 版本同步与试用

以 `app/build.gradle.kts` 的 `versionName` 为准，升级时递增 `versionCode`。同步桌面 package 与锁文件、服务端 pyproject 与 uv.lock、vibelab.yaml、AGENTS.md 和版本记录。运行 `node --test tools/project.test.mjs` 检查一致性。提交配置的版本与后台在审版本分别记录在[路线图](ROADMAP.md)。

<a id="version-diagnostics"></a>
### 核对实际版本与角色

1. 使用包含本轮修改的开发构建。头显点控制台左上角「PICO · 诊断」，Windows 在「设置 → 版本诊断」查看。两端分别点「复制诊断」。电脑显示最近一次预览，头显显示当前舞台。旧安装包不会因仓库更新而增加入口。
2. 对照应用版本、构建号、源码提交前 12 位和修改状态。代码来自 Git 时以构建时工作区为准。标有本地修改的包还需要原工作副本才能复现。隔离工作副本由构建工具传入 `SAC_BUILD_REVISION` 和 `SAC_BUILD_TREE`，缺少可靠来源时显示未知。切勿根据 6.1.0（36）直接推断所属渠道。
3. 对照加载结果、模型版号与 SHA-256 前 12 位。电脑读实际交给 Three.js 的字节。头显读取舞台加载成功的文件，打开诊断时才计算摘要。大肥鱼的制作版号来自 `asset.extras.remaster`。电脑与头显可以使用不同精度的文件，各自核对对应文件的完整摘要。未预览、正在加载、失败或已回退时先检查所选角色和模型配对。

### 安装包检查

先按[资源说明](ASSETS.md)检查干净构建，再用 `desktop/build/VRCompanion.exe --preview` 生成概览和迷你窗口截图。预览会向构建目录写入 `preview.png` 和 `mini.png`，再次核对打包清单前请将截图移出。请勿将本机回环地址填入独立头显。详见[试用记录](TASKS.md#trial-600)。

<a id="pc-codex"></a>
## Windows 客户端找不到 Codex

从桌面快捷方式启动，打开「设置 → Codex CLI → 重新检测」。检测器现会只读查询当前用户的 `AppModel\Repository\Packages`（`OpenAI.Codex_*`）并仅探测可信 CLI 子路径（如 `app/resources/codex.exe`），不再依赖开发终端 PATH，也不会误选 `app/Codex.exe` 或递归扫描缓存目录。若仍显示不可用，另开普通 PowerShell，运行 `Get-Command codex -All` 和 `codex --version` 对照候选状态。

如果已经安装独立 CLI，可在当前 PowerShell 会话把 `$env:CODEX_PATH` 指向受信任、可执行的 Codex 文件完整路径。等现有任务结束后从托盘退出，再从该会话运行 `./desktop/build/VRCompanion.exe`，核对概览是否显示版本。关闭窗口只会收起到托盘。不要把某台电脑上的安装路径提交到仓库。

<a id="pico-emulator-trial"></a>
## PICO 模拟器复测

先运行 `pico-cli emulator doctor`。本次 Windows 虚拟化、SDK 和模拟器包均通过检查，但启动时仍出现过 `vsync_normalization_failed`。未确认它与离线的因果关系。以下命令复用本次测试实例，其他电脑请先用 `pico-cli emulator list` 核对名称。首次隔离测试可使用 `pico-cli emulator start --version 6.3.1 --new-instance`，保留旧版升级样本。

```powershell
.\gradlew.bat assembleDebug assembleDebugAndroidTest
pico-cli emulator start --version 6.3.1 --avd Pico_Emulator_6_3-2
```

### Windows 双显卡启动后掉线

本机 PICO 6.3.1 默认选择 NVIDIA GeForce RTX 5070 Laptop GPU，出现过尚未进入测试就离线的情况。一次转储指向 `nvoglv64.dll` 访问异常，另一次启动报告 `VK_ERROR_NATIVE_WINDOW_IN_USE_KHR`。强制软件渲染时又因 GuestAngle 缺少可用 Vulkan 支持而退出。这些是不同尝试，不能据此判定所有机器的根因。

本次有效的办法是仅为模拟器进程指定 AMD Radeon 610M 的 Vulkan 驱动。若默认启动失败，确认旧实例已经退出，在装有 AMD 驱动的双显卡电脑上用下面的命令替代上面的启动行。脚本恢复当前终端的环境变量，不改全局显卡设置。若检出多份清单，请先确认当前驱动对应的文件。

```powershell
$drivers = @(Get-ChildItem "$env:windir/System32/DriverStore/FileRepository" -Recurse -Filter amd-vulkan64.json -File -ErrorAction SilentlyContinue)
if ($drivers.Count -ne 1) { throw "Expected one AMD Vulkan manifest, found $($drivers.Count)" }
$oldIcd = $env:VK_ICD_FILENAMES
$oldDrivers = $env:VK_DRIVER_FILES
try {
    $env:VK_ICD_FILENAMES = $drivers[0].FullName
    $env:VK_DRIVER_FILES = $drivers[0].FullName
    pico-cli emulator start --version 6.3.1 --avd Pico_Emulator_6_3-2
} finally {
    $env:VK_ICD_FILENAMES = $oldIcd
    $env:VK_DRIVER_FILES = $oldDrivers
}
```

在启动日志中找 `Selecting Vulkan device` 确认实际显卡。本次换用 AMD 后完成两次冷启动与三项仪器测试。其他硬件组合待验证。

### 安装和验证

```powershell
adb devices
$serial = 'emulator-5554'  # 替换为本次模拟器序列号
$pkg = 'com.example.picospatialdemo.pa7f3c912'
adb -s $serial emu avd name
adb -s $serial shell getprop sys.boot_completed
```

确认实例名称正确且启动值为 `1` 后继续。仅出现 `device` 时包管理器可能仍会报 `device is still booting`。

```powershell
adb -s $serial install -r app/build/outputs/apk/debug/app-debug.apk
adb -s $serial install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s $serial shell dumpsys package $pkg | Select-String 'versionName|versionCode'
adb -s $serial shell am start -W -n "$pkg/.platform.LaunchActivity"
adb -s $serial shell pidof $pkg
```

用 `pico-cli capture screenshot -d $serial --spatial --size 960x540 -o build/stage.png` 核对空间画面。普通截图可能遗漏空间图层。检查角色窗口和面板是否可见、是否响应。若离线，保留启动日志与 `adb -s $serial logcat -b crash -d` 的本地结果，区分模拟器退出和应用异常。启动请求返回成功不足以确认窗口已经显示。

设备稳定后，在另一个终端进入 `bridge` 运行 `uv run python console_fixture.py`，再从项目根目录执行以下检查。使用独立测试实例，测试会切换连接地址。模拟任务只走回环，不调用真实模型或电脑命令。

```powershell
adb -s $serial reverse tcp:18766 tcp:18766
try {
    adb -s $serial shell am instrument -w -e class "$pkg.MotionSmokeTest#playOffline" -e console yes "$pkg.test/androidx.test.runner.AndroidJUnitRunner"
} finally {
    adb -s $serial reverse --remove tcp:18766
}
```

预期输出 `OK (1 test)`。用例检查动作状态、格式化中文输出、原始输出、诊断流和取消状态。真机配对、实际语音和旧版升级仍需单独验收。

## 从干净检出开始

使用 Windows 11、Git、uv、Python 3.11、Node.js 22、JDK 21、Android SDK Platform 35、.NET Framework 4.8 和 WebView2 Runtime。用 Android Studio 设置 SDK，或设置环境变量 `ANDROID_HOME` 和 `JAVA_HOME`。仓库提供 Gradle Wrapper。首次构建需访问 PyPI、npm、NuGet、Google Maven、Maven Central 和 PICO 的 Volcengine Maven 仓库。

在仓库根目录打开 PowerShell。未装头显、显卡或云密钥时也可以执行以下检查。

```powershell
node --test tools/project.test.mjs tools/portrait_shading.test.mjs
uv run --project bridge --frozen --python 3.11 python -m unittest discover -s bridge -v
npm.cmd ci --prefix desktop --no-audit --no-fund
node --test desktop/cli.test.mjs
powershell -NoProfile -ExecutionPolicy Bypass -File desktop/build.ps1
.\gradlew.bat testDebugUnitTest assembleDebug
uv run --no-project --python 3.11 python tools/test_build_outputs.py
uv run --no-project --python 3.11 python tools/check_build_outputs.py
```

最后两步用于干净检出。设置 `ANDROID_HOME` 或 `ANDROID_SDK_ROOT`，检查脚本会从已安装的稳定版 Build Tools 选择 `aapt.exe`，读取实际 APK 清单，再读取 Windows EXE 文件版本。资源内容对照当前 Git 提交，详见[核对范围](ASSETS.md#干净构建核对)。个人工作区包含本地角色时应预期检查失败，请在独立检出里重建，保留个人文件。

完整 Windows 构建会写入 `desktop/build`。若已有实例在运行，另用干净检出目录验证，避免替换正在使用的 DLL 和 EXE。只改 React 时可先运行 `npm.cmd --prefix desktop run build`。该命令只打包 JS 和 CSS，入口 HTML、图标和模型由完整构建复制。首次构建请使用完整脚本。已有缓存时可在 Gradle 命令后加 `--offline`。

## 运行与调试

1. 需要语音识别时运行 `uv run --project bridge python bridge/setup_models.py`。未安装时保留文字输入。
2. 首次配置可运行 `if (!(Test-Path bridge/.env)) { Copy-Item bridge/.env.example bridge/.env }`。离线调试写入 `NAIWA_MODE=local` 和 `NAIWA_TTS=off`。不要覆盖已有配置。Agent 模式可设置 Gemini 或兼容 Chat Completions 的模型服务。Live 模式单独处理语音。
3. 运行 `desktop/build/VRCompanion.exe`，在专用网络查看监听地址。不要同时启动 `start-vr-agent.cmd`。首次配对需要 Windows 控制中心；已配对会话可在「设置 → 电脑操作权限」选择逐次确认、工作区放开（默认）或完全放开（保存在 `bridge/data/tool_policy.json`，也可用环境变量 `VR_TOOL_POLICY` 覆盖）。桌面隐藏至托盘后仍在运行。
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

CosyVoice 需 NVIDIA 环境及本地权重。先配置识别模型，再用 `uv run --project bridge python bridge/setup_voice.py cosy` 安装。用 `--check-only` 复验已安装引擎。空闲未占用 GPU 时，可运行 `uv run --project bridge python bridge/setup_voice.py --seed-reference whale`（或 `dragon`）利用已安装的 Qwen3-TTS 生成本地参考音频与文本供 CosyVoice 3 按角色缓存。设置 `NAIWA_TTS=cosy` 后启动时静默预热，设置 `NAIWA_KEEP_WARM=0` 可回到按需加载。预热会占用显存。桌面「对话」耗时截至第一包发送，不能等同于头显实际听到的时间。

原版角色可用 `uv run --project bridge python tools/animate_naiwa.py whale` 和同命令的 `dragon` 参数重建。非公开人物资源见[资源说明](ASSETS.md)。本地验收使用头显同名角色，在桌面逐个切换，放大检查脸部、衣摆和袜子有无错色，观察待机与挥手时袖口、手指和头发是否拉伸。对静态模型只检查画面、字幕和角色回应。检查完记录是否在真机验证过。

### 休眠和唤醒

在独立 PICO 模拟器上启动 Debug 应用，确认有待机动作后执行以下检查。请勿对正在使用的真机执行休眠命令。

```powershell
$device = "emulator-5554"
$appPid = adb -s $device shell pidof com.example.picospatialdemo.pa7f3c912
try {
    adb -s $device shell input keyevent KEYCODE_SLEEP
    Start-Sleep -Seconds 20
} finally {
    adb -s $device shell cmd power wakeup 0
}
Start-Sleep -Seconds 4
adb -s $device logcat -d --pid=$appPid -s NaiwaRig:I
```

同一进程在 `Display interactive=false` 与 `Display interactive=true` 之间不应发出新的动作指令。唤醒后应恢复当前状态的动作。预览测试需在屏幕唤醒时运行。日志不能证明实际节能幅度或首帧显示时间。

### 区分动作播放和画面验收

[角色预览测试](TASKS.md#portrait-qa)默认核对模型加载和播放器接受动作。要检查应用侧是否持续收到界面刷新回调，在预览命令的测试运行器参数前加 `-e requireFrames yes`，单独运行，不与 `-e fixture yes` 合用。查看 `adb -s emulator-5554 logcat -d -s PortraitPreview:I` 中当前进程的记录。

采样约 12 秒，每 250 毫秒检查一次屏幕交互状态。若检测到休眠、回调间隔少于 60 个或覆盖时间不足 10 秒，`uiCallbackP95Ms` 标为 `unavailable`，严格模式下测试失败。有效时报告 Android 主线程刷新回调间隔的第 95 百分位。这个回调不保证每帧都已渲染和显示，不能填入设备验收表的帧耗时栏。

在休眠头显上，系统可能同时报告 `Total frames rendered: 0` 和一个看似有效的百分位数。此时保留验收表中的空值。实际空间画面仍需佩戴头显，用空间渲染性能工具复核。

### V55 角色候选

从[V55 提裙与落脚](CHARACTER_ART.md#whale-v55)和[头显动画与设备回读](docs/WHALE_PICO51.md)开始。使用 `python tools/whale_trial.py --version 55 --pair` 在本机私有工程生成 V19、V55 和配套测试 APK。先用 `whaleMorphPlayback` 和 `-e whaleVersion 55` 核对形态与阴影，核实后再开始长时测量。[同机三轮验收](docs/WHALE_ACCEPTANCE.md)单独记录设备观测值。既有单轮工具可诊断回调和内存采样，无法替代实际帧时与峰值。

### V19 与 V30 同机对照

只在获准试装的测试设备上执行。两次都使用同一版应用代码、同一台头显、相同等身设置、刷新率及启动条件。每次预先安装对应模型的调试包和含本测试的 Android 测试包，确保头显唤醒、服务断开、无动作预览。稳定版和候选共用应用 ID，切换调试包会替换设备上现有应用。下列命令只运行测试，不负责切换安装包。

```powershell
$pkg = 'com.example.picospatialdemo.pa7f3c912'
$version = 19  # 换到 V30 候选后改成 30 再运行一次
$report = "build/portraits/v$version-measurement.txt"
adb -s $serial shell am instrument -w -r -e class "$pkg.MotionSmokeTest#whaleCandidate" -e whaleCandidate yes -e whaleVersion $version -e requireFrames yes "$pkg.test/androidx.test.runner.AndroidJUnitRunner" | Set-Content -Encoding utf8 $report

# 两轮均完成后
node tools/compare_whale_trials.mjs build/portraits/v19-measurement.txt build/portraits/v30-measurement.txt
```

测 V30.2 时设置 `$version = "30.2"`，使用与该版本配套的测试 APK。对照命令为 `node tools/compare_whale_trials.mjs build/portraits/v19-measurement.txt build/portraits/v30.2-measurement.txt --v30.2`。脚本区分 V30 和 V30.2，拒绝用其他版本的数据代替指定候选。

测[完整几何候选](CHARACTER_ART.md#whale-full-geometry)时设置 `$version = "30.31"`，比较命令为 `node tools/compare_whale_trials.mjs build/portraits/v19-measurement.txt build/portraits/v30.31-measurement.txt --v30.31`。对照原减面版时另测 `30.3`，文件名与参数分别使用 `v30.3-measurement.txt`、`--v30.3`。保留各自原始记录，按相同场景对比两个候选的帧时与内存。

先将 `$serial` 设为目标设备。未指定 `whaleVersion` 时仍要求 V30。测量后核对模型版本、48 段动画和候选的头显标记。只比较本次测试结果中的 `whaleMeasurement`，无需保存整台设备的日志。结果文件留在本机。脚本拒绝跳过、失败、混入多次结果、版本反置和样本不足的数据。它不读取设备标识，需自行保持测试环境一致。

`delta` 为指定候选减 V19，按列名区分毫秒和 KiB。加载、待机、跪坐转挥手及挥手转倾听以日志观察时刻计，包含轮询与日志读取开销。四个 PSS 点分别在启动前、待机、跪坐和打断后采集，不能据此推断内存峰值。两个回调百分位只作主线程诊断。重复冷启动比较时按轮次分开保存。实际渲染帧时和佩戴反馈单列。

### CosyVoice 3 本机复测

跨段测试在后台读取音频块时计时，避免将播放端取出预存数据的时间当成生成时间。`buffer_ms` 从收到前段合成结束标记算到本地播放时钟结束，包含尾部补零。`next_ms` 从同一标记算到读到后段首块。两者之差 `margin_ms` 为正表示后段提前就绪，为负表示音频供应晚于播放时钟。用负值的绝对值对照 `wait_ms` 检查是否还有调度等待。以上都不代表头显实际缓冲量。

运行 `uv run --project bridge python bridge/bench_transitions.py --compare` 对比同一段文字在第一句或第二句后分段的效果。每个角色先用独立短句加载参考音，再按短、合并、合并、短的顺序运行。两组均使用实际预取和播放时钟，工作进程发生变化时中止。对照 `first_ms`（请求至首块）、`onset_ms`（首块等待加上前导低电平的估算值）和 `wait_ms`。两种方案的停顿位置不同，不能据单个分段边界推断整段听感。避免同时运行其他高负载任务。

在仓库根目录执行 `uv run --project bridge python bridge/bench_transitions.py` 测长回复衔接。需要常驻 CosyVoice 和奶蛙、大肥鱼的本地音色。工具使用真实分句、预取和播放时钟，音频帧仅在内存中计数，缺少音色时不回退到 Windows。每个分段边界的 `wait_ms` 是前段播放结束到取到下一段的等待，`tail_ms` 和 `lead_ms` 分别是处理后前段尾部和后段开头绝对值不超过 180 的时长。三者相加得到估计停顿 `pause_ms`。该值包含自然停顿和淡出补零，未计网络、头显播放和段内缺口。

检查合成是否跟得上播放时，查看 `bench_synthesis.py` 的 `blocks`、`gap_ms`（累计缺口）和 `max_gap_ms`（最长一次缺口）。估算假定收到首块立即播放，按裁剪后的 24 kHz 音频长度累积可播时长。下一块到达时若已耗尽缓冲，仅计入本次等待，并从该块重新计时。句内停顿仍属于可播放的音频。按角色和引擎查看 `streaming` 中的多块句数、出现缺口的句数、最长单次缺口和每句累计缺口的 P95。单块结果不参与，全部单块时省略此项。网络、头显缓冲及播放设备不在估算范围内。

6.1.0 之后的首句优化可用固定测试第 1 句复测。常规裁剪最多 120 毫秒，达到上限时检查原始首块第 180 毫秒起的连续零值，最多额外移除 180 毫秒。零值区末尾至少留 60 毫秒，额外裁剪后首块至少留一秒。用同一段原始音频对比两版，检查非零采样顺序和值，另核对实际播放是否出现断续。后续句与后续音频块不应用此优化。

排查首包已到但仍要等一会儿才出声时，查看每句的 `trimmed_ms`（首块已裁时长）、`lead_ms`（剩余前导低电平时长）与 `tail_ms`（末尾低电平时长）。工具按 24 kHz PCM16 跨块查找首个和末个绝对值超过 180 的采样点，不计句中停顿。按角色和实际引擎汇总中位数与 P95。测量位于播放淡入淡出之前，噪声和轻声都可能影响结果，不能据此判定杂音或直接裁掉低电平片段。

对比解码速度时，先在 PowerShell 设置 `$env:NAIWA_COSY_GRAPH="0"`，运行 `uv run --project bridge python bridge/bench_synthesis.py --verify`。再改为 `"1"` 并重复命令。结束时恢复原环境变量。需安装本机 SenseVoice。检查标准错误中的 `CosyVoice CUDA graph verified`，确认加速已启用。默认在支持的 Qwen2 SDPA 半精度模型上尝试加速，启动时对比两个连续位置的隐藏状态。自检失败时使用常规解码。批量输入或提示与最大生成长度之和超过 1024 个 token 时，单次请求走常规路径。

`--verify` 在计时结束后将每句完整音频从 24 kHz 转为 16 kHz 交给本机识别，比较保留字母、数字和汉字的文本。按实际引擎查看 `matches` 和 `checked`，用 `exact_match=false` 的句子编号查找需复听的原文。识别差异可能来自合成或识别，需另听音色、停顿和杂音。

在仓库根目录执行 `uv run --project bridge python bridge/bench_synthesis.py`。需安装本地 CosyVoice 3，预留显存。工具用独立进程预热一次，将 20 句固定文本逐句交给三个角色朗读。仅在内存中处理音频，不连接头显、不调用对话模型、不执行文本中的指令。缺少角色参考音时尝试 Windows 本地语音。控制台输出按角色和实际引擎分开的统计，诊断信息走标准错误。

`first_ms` 是请求到首块 PCM 的时间，`done_ms` 是同一起点到合成结束的时间，`audio_ms` 是生成的音频长度。静音、异常和超时单列，不纳入中位数与 P95。首块可能含静音。此处的 `local_synthesis` 结果不能用于 08c 设备验收。设备验收表另列停顿检测、识别、模型首句、合成、发送和播放六个阶段的中位数与 P95。

检查首段静音时，用奶蛙和大肥鱼各生成“请把蓝色的书放在桌子上。”“今天出门记得带雨伞。”“先坐下来喝杯茶吧。”。对同一次合成只将首块交给 `speech.trim_quiet_lead`，拼接未经处理的后续块。24 kHz PCM16 单声道每 48 字节为 1 毫秒。对照原始与处理后长度，以 SenseVoice 复听并另验首字清晰度。减少的时长仅表示音频前导部分变化，不能计作 GPU 推理提速。

本机已安装 CosyVoice 3 和 SenseVoice 且显存充足时，在仓库根目录运行 `uv run --project bridge python bridge/bench_interrupt.py`。工具使用独立常驻进程和固定句子，全程不启用麦克风、不播放或保存录音。没有模型时可在 `bridge` 下运行 `uv run python -m unittest test_bench_interrupt` 测试流程。

工具依次在收到首块后、请求发出 400 毫秒后但首块到达前、连续两次打断后测试恢复。连续场景先收到首块就关闭第一段，立即请求第二段，400 毫秒后再次取消。每次从最后一次打断开始计时。`release_ms` 表示旧请求释放时间，`next_first_ms` 已包含该时间，两项不能相加。进程重启或错过首块前的打断窗口都会使测试失败。

新句统一使用“请把蓝色的书放在桌子上。”，与旧句的内容分开。`audio_ms` 是新句音频长度，`exact_match` 表示去除标点和空格后 SenseVoice 的识别结果与新句是否完全相同。识别结果仅供排查，仍需另验听感、残音和头显实际播放。该对照不计入 08c。

升级 CosyVoice 源码时复查 `voice_worker.interruptible_cosy` 对语言模型迭代器与 `token2wav` 的依赖。取消后仍需让上游执行清理并读完协议尾部，不能将旧音频交给下一个请求。

使用独立的语音服务实例，确认显存足够。保留相同模型、参考音和语速，分别使用 `NAIWA_COSY_COMPACT=0` 和默认设置重启服务。以 `LocalVoice.configure("cosy")` 到预热任务结束测启动耗时。常驻模式下仅复用奶蛙固定自我介绍前半句，需与普通句分开记录。

用同一个 `LocalVoice` 实例，依次以 `naiwa` 和 `whale` 调用 `chunks("cosy", "今天天气不错，带上我一起去散步吧。", role)`，重复三轮。每轮记录请求到首块 PCM 的时间，读完整个流后再取 `peak_mib`。大肥鱼首次加载参考音的耗时单列。此处记录的是 PyTorch 峰值分配量，整卡显存还包括驱动与其他进程。首包时间不含识别、语言模型、网络和头显播放。端到端对照仍按 08c 进行。

### 模拟器口型与打断

在独立模拟器安装包含本地动画模型的 Debug APK 和测试 APK。确认本机端口 18765 空闲，在仓库根目录第一个终端执行 `uv run --project bridge python tools/motion_fixture.py`。它发送合成音频、停顿和打断事件，声明关闭音频输入，不调用模型服务。另一个终端执行以下命令，设备序列号按实际模拟器修改。

```powershell
$device = "emulator-5554"
$pkg = "com.example.picospatialdemo.pa7f3c912"
adb -s $device reverse --no-rebind tcp:18765 tcp:18765
if ($LASTEXITCODE) { throw "无法建立测试端口映射" }
try {
    adb -s $device shell am instrument -w -e class "$pkg.MotionSmokeTest#portraitPreview" -e portrait dragon -e fixture yes "$pkg.test/androidx.test.runner.AndroidJUnitRunner"
} finally {
    adb -s $device reverse --remove tcp:18765
}
```

查看结果是否显示 `OK (1 test)`。测试核对播放器接收非零口型、停顿回零及打断后切回聆听。它无法测量显示与声音之间的实际时间差，也不能证明嘴唇的变形幅度自然。更换角色后需重新启动一次性测试服务。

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

在 Windows 控制中心「设置 → 08c 语音计时导出」开启采集，默认关闭。逐句选择场景（`cold`、`warm`、`barge_in`）和编号 1–20，点击「标记下一句」。结束后点击「导出脱敏 JSONL」。文件位于所选工作区的 `build/acceptance/voice-timing-<role>-<mode>.jsonl`，含临时连接代号、角色代号、样本编号和计时字段。文件名中的场景表示最后选中的场景。

**标记前先等上一句结束。** 第一条带语音识别计时且发出首包的标记样本锁定本轮角色。文字输入与其他角色的请求不占用编号。换回原角色可继续，改测其他角色要先导出再重置。多台头显连接时只让待测头显发起对话，避免同角色串入。回执必须来自同一连接和同一轮次。

关闭采集前等候最后一条播放回执。关闭时尚未确认的样本会记为 `missing_ack`，重新开启也不会补写。收到回执后仍需核对阶段是否完整。导出后如有新回执，重新导出再重置。已有文件会保留，新文件自动追加编号。每份文件包含当时整轮记录，同一角色取对应的一份，避免拼接后重复计数。写入失败时先检查目录权限和磁盘空间，在关闭服务或重置前重试。

先用 `cd bridge` 和 `uv run python -m unittest -v test_voice_bench` 验证统计。离线套件使用文本输入和模拟播放数据，来源标为 `synthetic`，跳过语音识别的样本会显示空的识别统计。设备报告单独生成，每份文件只放一组相同设备、网络、角色和引擎配置的测量。

在本地准备 UTF-8 JSONL。每句先写一行 `sample` 标注，再放对应的桌面 `timing` 事件。连接断开时保留 `offline` 事件的类型和连接编号。仅摘取计时字段，去掉进程消息的 `@vr ` 前缀，用一致的代号替换连接编号。不要保存完整进程日志、对话、令牌或网络地址。以下数据只演示格式。

```jsonl
{"type":"sample","roleId":"naiwa","mode":"warm","sentence":1,"connectionId":"a","turnId":1}
{"type":"timing","connectionId":"a","turnId":1,"endpoint":200,"asr":120,"firstSentence":340,"synthesis":550,"send":5,"audioSource":"audio_track","receiveMs":8,"writeMs":20,"playback":65}
{"type":"offline","connectionId":"a"}
```

在仓库根目录运行 `python bridge/voice_bench.py "$env:TEMP/voice-run.jsonl"`。按 [固定句集](bridge/voice_bench.py) 以 1 到 20 编号，分别标注 `cold`、`warm`、`barge_in`。连接和轮次共同确定一次尝试。无播放字段的初步计时不结算，重复回执不重复计数。重连后更换连接代号。重复句子编号或重复登记同一轮会报错。

每组的成功数、未登记句数和各原因失败数之和应为 20。`missing_sentences` 列出未登记句子编号，`failed_sentences` 按句子编号列出断线、回执缺失、旧来源或无效计时。中位数与 P95 只使用成功样本，空组返回 `null`。只有热启动 20 句全部成功才判断是否达到 3 秒目标。模拟结果仅用于回归，设备阶段合计仍需与实际听感对照。

### 生成设备验收记录

在仓库根目录运行以下命令。表单和摘要默认写入 Git 忽略的 `build/acceptance/`。工具只读取本地文件和当前 Git 提交，不会连接设备、录音或上传报告。

```powershell
python -X utf8 bridge/acceptance.py init
python -X utf8 bridge/acceptance.py report
```

1. 在待测版本上初始化。核对 `record.json` 里的提交、版本和构建号与实际设备一致后再填“通过”。初始化只读取源码版本，无法识别已安装的应用。重复初始化会保留原记录。另一轮在每条命令后加相同的 `--dir build/acceptance-02`。
2. 按表尾选项填写设备、网络、角色、引擎、预热和回退情况。系统版本只填数字和点组成的版本字符串。帧耗时 P95 和峰值内存填正数，缺失的测量保留 `null`。逐项填写“待验”“通过”或“失败”。不要填设备序列号、账号、网络地址或对话。
3. 按[延迟报告格式](#生成延迟报告)准备同一环境的标注文件。运行 `python -X utf8 bridge/acceptance.py report --events "$env:TEMP/voice-run.jsonl"` 更新 `report.md`。每次生成都会改写摘要，不带计时文件时三组都标为待验。输入须为标注后的 JSONL，不接受模拟报告或完整进程日志。
4. 摘要只输出固定字段、汇总值和失败句子编号。核对实机版本、填齐环境、确认已预热且没有回退，并且热启动 20 句全部成功后，才对该组判断 3 秒目标。计时来源需由测试者确认。真实听感、帧耗时与资源分发仍需人工复核。

<a id="voice-matrix"></a>
### 三角色共 180 句验收

每个角色独立录制三个场景，各 20 句。初次执行 `init-all` 会为三个角色分别创建表单。按上文核对两端版本，填写各自的 `record.json`。示例使用最后一个场景为打断恢复的三份记录，实际路径以导出结果为准。

```powershell
$dir = "build/acceptance"
python -X utf8 bridge/acceptance.py init-all --dir $dir
python -X utf8 bridge/acceptance.py report-all --dir $dir `
  --naiwa "$dir/voice-timing-naiwa-barge_in.jsonl" `
  --whale "$dir/voice-timing-whale-barge_in.jsonl" `
  --dragon "$dir/voice-timing-dragon-barge_in.jsonl"
```

汇总写入 `report-all.md`。省略某个角色的文件参数会保留其 60 个空位。三份表单需要相同提交、版本和构建号。带标签的记录须与表单角色一致。旧的无角色标记数据可单独用 `report` 复核。混用标签或把同一角色文件填给另一个角色会报错。各阶段中位数只用成功样本，优先复测最耗时的环节。三种场景均要核对首尾杂音和插话残音。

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

在头显测试时分别加载原版龙娘、带骨骼的白龙娘、旧静态龙娘和回退模型，核对表情、字幕、打断和任务状态。调试只用测试资源，不覆盖个人模型。

## 跨端验收

先核对[任务书](TASKS.md)的未通过项。只在独立检出、临时数据库和模拟设备上复现。下列命令在 `bridge` 目录执行，覆盖部分服务与组件，不需要真实音频或生产数据。

```powershell
uv run --frozen --python 3.11 python -m unittest -v test_release_gate_g1 test_pairing test_trusted_reconnect
uv run --frozen --python 3.11 python -m unittest -v test_memory_migration test_memory_share test_task_journal test_proactive test_auto_behavior
```

静默与回滚联调用 `uv run --frozen --python 3.11 python -m unittest -v test_release_gate_g1.ReleaseGateG1Tests.test_g1_migrated_workspace_silence_restart_and_rollback test_memory_migration`。用例只操作临时匿名库。先迁移，再用配对头显检查显式预约与默认静默。桌面暂停提醒后重启模拟服务，确认两台头显都保持静默。解除暂停后同时发送休息请求，只应收到一条文字提醒，全程不应出现二进制音频。关闭模拟服务后回滚，检查原有记忆、预约和 SQLite 完整性。

构造匿名旧库时，按 `str(workspace.resolve())` 写入工作区标识，与运行时的查询方式一致。Windows 自动检查环境的临时目录可能使用 8.3 短路径，直接用原始目录字符串会让同一工作区对应两个标识。

重复迁移会生成独立的默认备份，显式指定已存在的备份路径会报错。演练时保存每次返回的 `backup_path`，按需要恢复的时间点选择。回滚会替换整个数据库，迁移后的变更不会保留。完整性和表结构检查无法鉴别备份属于哪个用户或工作区。

任务联调用 `uv run --frozen --python 3.11 python -m unittest -v test_release_gate_g1.ReleaseGateG1Tests.test_g1_approval_and_paired_task_recovery`。两台模拟头显使用同一回环地址和不同配对凭据。第一台发送文字请求，桌面命令处理器先拒绝一项，再批准另一项。检查第一条任务消息为 `awaiting_approval`，批准后才出现 `running`。执行中断开连接，第二台即使持有任务 ID 也不能接管、取消或读日志。原设备通过 `resume_session` 取回进度、控制台输出及最终结果。核对模拟执行器调用次数和临时任务库记录。用例不运行真实命令。

单独复现记忆隔离用 `uv run --frozen --python 3.11 python -m unittest -v test_release_gate_g1.ReleaseGateG1Tests.test_g1_paired_memory_through_desktop_and_headset_messages`。该用例通过本机 WSS 发送头显消息，调用桌面命令处理器，使用临时 SQLite 库和模拟模型。模型回显当前记忆和前几轮对话，便于检测撤销后从历史回复重新带入的内容。测试不操作桌面界面，不连接云端。

桥接每次请求模型前比较可见记忆。上一轮可见的条目消失时，清空该会话传给模型的短期对话历史，避免转述内容残留。只新增条目且旧条目仍可见时保留对话。此处理不会删除已显示的字幕，也无法撤回已经发送的请求。

本地助手连接先发送 `start`。首次配对使用 `pair_request` 和 `pair_status`，Windows 通过私有管道确认。头显在收到已连接状态并核验宿主后用 `resume_session` 恢复任务。连接成功只证明当前会话可用，另测断线后语音轮次重置和换地址。设备 ID、角色和工作区要在写入和读取两端一致。对照页面实际发出的消息检查数据，避免测试替页面补齐遗漏字段。
