# VR Agent Companion 开发任务书

[路线图](ROADMAP.md) · [开发手册](DEVELOPMENT.md) · [版本记录](CHANGELOG.md) · [安全边界](SECURITY.md)

## 2026-12-26 · Neon 交付验收

**结论为部分通过，暂缓发布。** 本次检查 [12 个提交](https://github.com/WhiteChristmas/VR-Agent-Companion/compare/a18276f...018ad5a)，基线为 `018ad5a`。5.4 至 6.0 是规划里程碑，当前构建标识仍为 5.3.0（34）。本记录只描述该提交，后续修复需附独立证据。

| 验收层次 | 结果 | 范围 |
| --- | --- | --- |
| [GitHub CI](https://github.com/WhiteChristmas/VR-Agent-Companion/actions/runs/51928287659) | 通过 | 原提交的 Windows 工作流 |
| 独立检出 | 212 项通过 | 桥接 142、Android 53、桌面 12、仓库 5。Windows EXE 和 Android Debug APK 构建成功 |
| 补充验证 | 3 组未通过 | 临时 Kotlin 测试、模拟桌面消息与匿名 SQLite、模拟拒绝审批。复现方式见下方，未计入 212 项 |
| 实机与发布 | 未验收 | 未连接头显、启用麦克风、调用付费模型、迁移用户库或替换运行中的程序 |

[现有 G1 测试](bridge/test_release_gate_g1.py)分开验证了本机 TLS 服务、记忆、任务日志、迁移和提醒策略。其中记忆测试直接传设备 ID，任务测试手工写入 PID 和批准记录。它们没有串起 Windows 页面、Android 客户端、审批和实际执行回执。

## 第一批 · 发布前必须修复

复验记录（2026-12-26）。01 见 `d9c7d4a`，02 见 `f442168`，03 见同次提交的 [任务日志测试](bridge/test_task_journal.py)。以下复现描述均针对原始基线。旧版任务表升级、拒绝后重连、首行输出保护、进程号复用、撤销最后一台设备后拒绝接续均已补测。真机验证仍未完成。

按下列顺序交付。每项先把复现步骤写成回归测试，再修复，实现与测试一起提交。只用模拟设备、临时目录和匿名数据。

### 01 · 重连后恢复语音（V1）

- [x] 在 [BridgeVoiceRepository.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/data/repository/BridgeVoiceRepository.kt) 隔离每次连接的音频轮次。旧连接的迟到帧和关闭事件不得影响新连接。（已加 `AudioTurnGuard.reset()` 并按连接实例新建 `turnGuard`；`VoiceViewModelTest` 与 `BridgeHandshakeTest` 覆盖同连接拦截、手动重连、换电脑与旧连接迟到帧/关闭。）
- 复现时对同一个 `AudioTurnGuard` 依次调用 `onTurnStart(4, 1000000)`、`onInterrupt(4)`、`onTurnStart(1, 2000000)` 和 `acceptAudioChunk(3000000)`。实测返回 -1（丢弃）。[新会话](bridge/agent.py)从 1 重新编号，仓库对象却一直复用旧的拦截状态。
- 验收要求旧连接的第 4 轮被丢弃，新连接第 1 轮首帧返回 1 毫秒且只确认一次。同一连接内仍要拒绝旧轮次。覆盖手动断开、自动重连和换电脑。

### 02 · 桌面记忆与头显使用同一设备（M1、M2）

- [x] [记忆页](desktop/src.jsx)明确选择已配对设备，查询、编辑、暂停、分享预览、确认和撤销均携带相同设备与角色。[桌面桥接](bridge/desktop_host.py)校验归属，回包携带上下文。切换设备时清空旧预览并丢弃迟到回包。（已补 `test_desktop_memory_device.py` 与 `cli.test.mjs` 的 `matchesMemoryContext` 回归测试；暂停记忆同时屏蔽私有事实与收到的共享摘要。）
- 复现时用临时库调用 `Desktop.command`，按页面当前请求发送 `remember` 给 whale，再发 `share_confirm` 从 whale 到 dragon，不附 `deviceId`。桌面可见一条事实和一条摘要，指定已配对设备读取两者均为空。原因是默认写入空设备分区。
- 验收要求设备 A 的修改和分享下一轮生效，B 与另一个工作区始终不可见。撤销后目标角色下一轮读不到摘要。无设备时明确显示本机分区或禁用操作，不得自动合并历史数据。确认“暂停记忆”对收到的共享摘要是否生效，并用界面文案和测试固定语义。

### 03 · 审批记录与任务接续（C2、T1）

- [x] [任务执行](bridge/agent.py)按真实审批事件更新[日志](bridge/task_journal.py)。分别记录请求、批准和开始执行时间，拒绝、过期、审批前取消均不得留下批准时间。摘要只保存必要信息，避免直接持久化文件内容或命令输出。（`guarded_executor` 新增 `on_audit`，`task_journal` 新增 `requested_at` 与 `sanitize_journal_summary`。）
- 复现时用空临时库创建 AgentSession，让 `guarded_executor` 的审批回调返回拒绝，调用 `_tool("list_workspace_files", {})`。执行器调用次数为 0，日志状态为 error，但 `approvedAt` 和 `startedAt` 都有值。
- [x] 实际任务接入可核验的进程信息和继续入口。Windows 仅在进程号和创建时间都匹配时保留运行中状态。没有证据时显示无法核实。（`run_streaming_subprocess` / `execute_tool` 转发 `on_pid` 落库；桌面任务页接入 `continue_task` 仅准备需重新审批的继续上下文。）
- 验收覆盖允许、拒绝、超时、取消、断线、重启。一个任务一条记录，旧任务不得自动复跑，继续需新审批，拒绝后执行器调用次数为 0。

## 第二批 · 补齐接入与测量

| 顺序 | 工作项 | 完成条件 |
| --- | --- | --- |
| 04 | P1、P2 可信重连 | [x] 头显和服务限制明文连接，未保存凭据的新地址需重新配对。按电脑 ID 和证书指纹共同校验历史任务。见 [Android 回归](app/src/test/java/com/example/picospatialdemo/pa7f3c912/VoiceViewModelTest.kt) 和 [桥接测试](bridge/test_trusted_reconnect.py)。换网、指纹展示和单设备撤销仍需真机验收。 |
| 05 | A1 主动提醒 | [x] [会话](bridge/agent.py)接入静默文字提醒和一小时暂停。显式预约与本地伸展独立。已补[双设备、跨午夜、重启和静默测试](bridge/test_proactive.py)。待真机检查 PICO 窗口焦点、勿扰、通话与 25 分钟计时。 |
| 06 | A2 动作能力 | [x] 新头显按实际加载的片段上报能力，旧客户端保留原有默认行为。已测[角色切换与字幕](bridge/test_agent.py)、[打断与任务结果](bridge/test_auto_behavior.py)、空列表到可动模型的恢复及过期回报。未真机注入模型加载失败或验证播放效果。 |
| 07 | V2 角色音色 | [x] [三角色测试](bridge/test_character_voices.py)覆盖夸奖、挫折、闲聊、工具失败各三轮，同一会话交替核对模拟语音、图片多句朗读和失败提示。已验证角色参数、口头禅隔离、[常驻进程请求](bridge/test_local_voice.py)和缺失参考音频时的本地回退。未实测 GPU 音色或真人听感。 |
| 08 | V1 延迟 | [离线基准](bridge/voice_bench.py)使用模拟数据。已接入音轨进度，扬声器出声时间仍需实测。用同一组 20 句分别报告冷启动、热启动和打断恢复的中位数与 P95。热启动端到端中位数目标 ≤3 秒。 |

### 08 的交付顺序

- [x] **08a 记录播放起点**（软件估计，见[采集口径](DEVELOPMENT.md#头显播放计时)）。在 [VoiceAudioEngine.kt](app/src/main/java/com/example/picospatialdemo/pa7f3c912/platform/VoiceAudioEngine.kt) 区分收到音频、写入成功和播放进度。首段静音不计作有效语音。每轮最多确认一次，旧连接、打断和清空缓冲后的回调不能算入新轮次。
- [x] **08b 验证统计**。[设备报告](DEVELOPMENT.md#生成延迟报告)按连接与轮次合并计时，分列未登记句子和失败原因。[桥接测试](bridge/test_voice_bench.py)覆盖缺失、断线重连、重复回执和来源隔离。首段静音、分段写入与回绕见 08a。已用模拟事件验证导入，尚无真机报告。
- [ ] **08c 设备测量**。按[路线图](ROADMAP.md)的口径跑三组固定句集，记录设备、网络、引擎、角色、预热状态及是否回退。对照首包与播放起点，定位主要耗时。等待设备时可继续 G1。

## 第三批 · G1 与 Q1 签收

- [x] **G1a 配对与记忆**。[回环联调](bridge/test_release_gate_g1.py)覆盖两台模拟头显、三个角色、两个工作区。已复现并修复撤销后历史回复仍带入摘要的问题。验证预览、确认、暂停、恢复、遗忘和单设备撤销。桌面命令直接进入消息处理器，未测界面。
- [x] **G1b 任务审批与断线接续**。[双设备回环测试](bridge/test_release_gate_g1.py)验证首条状态为等待确认，拒绝后执行 0 次，批准后断线重连、重复恢复仍只执行 1 次。另一设备无法接管、取消或读取日志。使用模拟执行器，未启动真实 Codex CLI。
- [ ] **G1c 静默与恢复**。串联默认静默、暂停、匿名库迁移和回滚，再执行[完整检查](DEVELOPMENT.md)。未授权读取、重复执行或未经许可主动发声均阻止发布。
- [ ] 安排设备窗口后验证 Windows 托盘配对、PICO 升级保留配置、Wi-Fi 切换、三角色、字幕、静音、打断、迷你工作室和工具拒绝。记录设备型号、系统、提交、构建号、帧耗时、峰值内存与脱敏结果。检查可分发资源和版本号。
- [ ] 每项完成时在此勾选并附提交、测试及剩余限制，同步路线图和版本记录。模拟结果不得代替真机记录。
