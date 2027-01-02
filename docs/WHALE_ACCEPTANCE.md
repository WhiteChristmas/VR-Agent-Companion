# 大肥鱼 V35、V40、V45、V50、V51、V52、V53、V54 与 V55 头显同机验收

[V55 观察重点](WHALE_GREETING55.md)　等身观察问候时指腹与裙面、后脚转向和落地滑动。跪坐后从正后、两侧斜后分别看裙摆下缘与尾根，记录哪一只眼、哪个方向和哪段动作出现空隙。起身过程中也要检查。

**当前保持 V19。** 本页说明如何取得和评审真实设备数据。工具只做本地检查，不连接设备，不安装应用，也不会启用语音或发布。没有获准使用的头显时，可准备模板、核对离线试装包、运行单测，佩戴与性能结论保持待验。

[精修计划与暂停条件](WHALE_PLAN.md#device) · [单轮测试](../DEVELOPMENT.md#v19-与-v30-同机对照) · [私有资源](../ASSETS.md)

## 1. 准备两份可比的包

每次选择一个候选，在同一份干净的应用代码上分别打包稳定模型 V19 和该候选。用 `git rev-parse HEAD` 记录完整提交号。两包和测试 APK 来自同一提交，应用仍使用同一应用 ID。试装会覆盖设备上已有的应用，须另获授权。保留可恢复的 V19 安装包。

在仓库根目录用 Node.js 22 或更高版本、Python 3.11 或更高版本执行。下文以 V55 为例。复核 V35、V40、V45、V50、V51、V52、V53 或 V54 时，将 `$version` 改为对应的数字字符串。已有验收记录时跳过初始化。

```powershell
$version = "55"
$dir = "build/portraits/v$version/acceptance"
python tools/whale_trial.py --version $version --pair
node tools/whale_acceptance.mjs --init --version $version
```

从本轮打印的 `Private trial` 目录复制 `v19.apk` 和 `app-debug.apk`，按下表命名。保留同一目录的 `app-debug-androidTest.apk` 做配套测试。两套应用共用一份隔离工程，编译时只替换该工程内的角色模型。两次构建均先清理该私有工程的应用构建目录，避免增量归档给旧模型预留的空隙影响体积对比。桌面预览包 `desktop-preview.zip` 和校验记录 `review.json` 留在本机。

| 候选 | 验收目录 | 对照包 | 候选包 |
|---|---|---|---|
| V55 | `build/portraits/v55/acceptance/` | `v19.apk` | `v55.apk` |
| V54 | `build/portraits/v54/acceptance/` | `v19.apk` | `v54.apk` |
| V53 | `build/portraits/v53/acceptance/` | `v19.apk` | `v53.apk` |
| V52 | `build/portraits/v52/acceptance/` | `v19.apk` | `v52.apk` |
| V51 | `build/portraits/v51/acceptance/` | `v19.apk` | `v51.apk` |
| V50 | `build/portraits/v50/acceptance/` | `v19.apk` | `v50.apk` |
| V45 | `build/portraits/v45/acceptance/` | `v19.apk` | `v45.apk` |
| V40 | `build/portraits/v40/acceptance/` | `v19.apk` | `v40.apk` |
| V35 | `build/portraits/v35/acceptance/` | `v19.apk` | `v35.apk` |

`whale_acceptance.mjs` 省略 `--version` 仍读取 V35。各目录分别保留对照包、表格和六份日志。请勿跨目录复用 V19 安装包或历史测量。初始化只新建 `observations.json`，重复执行会拒绝覆盖。重新试验前先将旧目录完整归档到本机私有位置。不要把个人日志、模型、试装包、原始测量或填写过的表格加入版本库。

```powershell
node tools/whale_acceptance.mjs --identity --version $version
```

[包内检查](../tools/whale_apk_identity.py)核对每个 APK 内唯一的 `assets/whale-portrait.glb`、模型版本、48 段动画和头显标记。V19 无交付标记。候选的 `remaster` 必须对应所选版本，例如 `Whale portrait study 45`，`profile` 为 `headset`，交付管线沿用 `whaleDelivery = 30`。输出的 `sha256` 是整包摘要，`portrait` 是包内模型摘要，`code` 是 DEX 和 Android 清单的组合摘要。两包代码摘要须相同，模型摘要须不同。与本机试装目录的 `review.json` 中 `headset` 项再核对一次。工具不校验签名或证明构建机状态。

## 2. 三轮冷启动

使用同一台已授权的 PICO 真机，保持同一次系统开机、场景、亮度、刷新率、应用目标帧率、角色尺寸和采集方法。每次启动独立应用进程。每轮先 V19，再测所选候选。保留原次序，热态数据另存。若中途重启设备、换包失败、发生静默回退或仪表用例跳过，请保留这组失败记录，在新的空目录重新准备完整对照。

| 轮次 | 先测 V19 | 选择 V55 时 | 选择 V54 时 | 选择 V53 时 | 选择 V52 时 | 选择 V51 时 | 选择 V50 时 | 选择 V45 时 | 选择 V40 时 | 选择 V35 时 |
|---|---|---|---|---|---|---|---|---|---|---|
| 第一轮 | `01-v19.txt` | `02-v55.txt` | `02-v54.txt` | `02-v53.txt` | `02-v52.txt` | `02-v51.txt` | `02-v50.txt` | `02-v45.txt` | `02-v40.txt` | `02-v35.txt` |
| 第二轮 | `03-v19.txt` | `04-v55.txt` | `04-v54.txt` | `04-v53.txt` | `04-v52.txt` | `04-v51.txt` | `04-v50.txt` | `04-v45.txt` | `04-v40.txt` | `04-v35.txt` |
| 第三轮 | `05-v19.txt` | `06-v55.txt` | `06-v54.txt` | `06-v53.txt` | `06-v52.txt` | `06-v51.txt` | `06-v50.txt` | `06-v45.txt` | `06-v40.txt` | `06-v35.txt` |

获准试装后，每次确认当前包、已断开电脑服务、没有动作预览、屏幕唤醒。按[开发手册](../DEVELOPMENT.md#v19-与-v30-同机对照)单独运行一次 `MotionSmokeTest#whaleCandidate`，设置 `whaleVersion` 为实际安装的模型版本。对照用 `19`，候选用 `$version`。使用 `-w -r` 和 `-e requireFrames yes`，将输出按上表命名到 `$dir`。无需录音、登录、开启摄像头或导出整机日志。只保留本次仪表结果。

在 `observations.json` 的 `runs` 中按顺序逐次填写。空缺保留 `null` 或空数组，不能用上一轮数据补齐。不要填入序列号、IP、账号、配对码、聊天内容或自由文本备注。

| 字段 | 填写方法 |
|---|---|
| `version`、`trialId` | 版本顺序已生成。将当次 `whaleMeasurement.trialId` 原样复制为带引号的十进制字符串，防止长整数丢失精度。它按本次系统开机后的单调时钟递增 |
| `apkSha256`、`commit` | 核对实际试装的 APK，填写小写 64 位整包摘要与 40 位应用提交号。工具再把仪表里的 `portraitSha256` 与本地 APK 模型摘要比对 |
| `platform`、`os`、`startup` | 使用 `picoDevice`、数字加点的系统版本和 `cold`。模拟器、热启动和真机冷启动分开建档 |
| `refreshHz`、`targetFps` | 分别填显示刷新率和实际应用目标帧率。目标帧率不能超过刷新率，不能用观测到的平均帧率代填 |
| `brightnessPct`、`heightM` | 亮度百分数与角色高度米数，沿用应用的 0.25–1.65 米范围 |
| `fallback` | 确认是否回退到其他形象或静态播放。未回退填 `false`，回退填 `true`，无法确认保留空缺 |
| `firstVisibleMs` | 从启动到目标形象首帧可见的实测毫秒数，使用与启动标记对齐的显示记录。日志中的 `loadObservedMs` 与 `idleObservedMs` 只能辅助定位 |
| `renderSource`、`renderWindowMs`、`frameMs` | 从 PICO 性能工具或系统追踪中提取应用真实渲染帧耗时，分别标为 `picoProfiler` 或 `systemTrace`。以本轮自动跪坐起始为共同锚点，覆盖挥手和聆听打断，截取相同时间窗。填写窗口毫秒数和该窗口全部逐帧毫秒值组成的 JSON 数组。至少 10 秒和 60 个有效样本 |
| `droppedFrames` | 同一窗口的实测掉帧数。只有确实没有掉帧时填 0。不可从主线程回调数换算 |
| `peakRssSource`、`peakRssKiB` | 用独立进程的 `VmHWM` 或同一进程完整追踪的 `rssTrace`，记录从启动到打断结束的最大常驻内存，单位 KiB。采集应在读取模型摘要前结束。四次 PSS 采样单列 |

工具能检查来源标签、范围、次序和摘要。是否确为同一台设备、传感器实测、同一时间窗和实际启动条件，需要现场人员核实。旧版仪表缺少摘要或试次编号时仍可做单轮诊断，完整验收要使用配套测试包重测。

## 3. 佩戴复核

在同一场景逐项对照 V19 与本次候选。每个 `review` 字段只填 `"pass"`、`"fail"` 或 `null`。只要一处可复现的问题仍存在，就记录失败。在本机另存动作、时间点、视角和复现步骤，便于下一位协作者定位。

| 复核字段 | 操作与判断 |
|---|---|
| `sameHeadset`、`sameScene` | 现场确认同一真机、同一测试场景和可比设备状态 |
| `desktopScale`、`lifeSize`、`closeUp`、`sideAndRear`、`stereo` | 分别检查桌面尺寸、等身、近脸、左右绕到背后和双眼画面一致性 |
| `eyelids`、`fingers`、`lace`、`hair`、`tailRoot`、`sitStand` | 检查眼睑与追视、握手与翻腕、花边、发丝、尾根。完整坐下再起身一次，检查膝前和后摆 |
| `noClipping`、`noFlicker`、`noStutter` | 检查穿插、破面、边缘闪烁和肉眼明显掉帧，明暗背景都要看 |
| `dragRelease`、`touch`、`buttons`、`interrupt`、`roleSwitch`、`sleepWake` | 验证拖放、触碰、等身按钮、动作打断、换角和休眠唤醒。确认没有遗留姿势或抓取状态 |
| `lipSync`、`noResidualSpeech` | 仅在另获语音测试授权后，按[真实对话用例](../ROADMAP.md#下一轮真机验收)检查口型、停顿、插话与旧语音残留。保留本机 CosyVoice 3 设置。未测保持空缺 |

## 4. 检查报告与回退

```powershell
node tools/whale_acceptance.mjs --check --version $version
node --test tools/whale_acceptance.test.mjs tools/compare_whale_trials.test.mjs
```

[三轮报告](../tools/whale_acceptance.mjs)以 JSON 输出，每轮列出 `V19`、所选的 `V55`、`V54`、`V53`、`V52`、`V51`、`V50`、`V45`、`V40` 或 `V35` 和候选减基准的差值。`diagnostics` 复用[单轮工具](../tools/compare_whale_trials.mjs)，`render` 列出独立采集的首帧、样本数、逐帧 P50 与 P95、掉帧和峰值内存。百分位使用升序第 ⌈样本数 × 百分比⌉ 项。有效数据不足时只看缺项，条件不一致的数字不可用于发布判断。

- 每轮以 `1000 / targetFps` 毫秒为预算。候选 P95 超预算或高于该轮 V19 的 1.10 倍时记一次，两个条件同时满足仍只记一次。按未舍入数据比较，正好达到阈值不计。三轮中至少两轮触发就保留 V19，优先定位回退原因。10% 是当前计划的排查建议。
- 候选三轮峰值 RSS 连续严格升高、任一人工失败、包身份不符、跳过或失败的测试都阻止替换。检查 `fail` 与 `missing` 定位问题。
- `hold` 或 `incomplete` 的退出码为 1，输入或工具错误为 2。`readyForReview` 的退出码为 0，只表示可以提交人工评审。仍需另行决定是否替换稳定版。需要恢复时，经授权使用同一份已核验 V19 包并复测基本交互。

只共享去标识的汇总与复现步骤。本流程不修改任何地区的 Vibe Lab。国区 6.1.0 送审与模型试装分开，发布进度见[路线图](../ROADMAP.md)。
