# 角色资源与来源

| 文件 | 来源与用途 |
| --- | --- |
| `whale.glb`、`dragon.glb` | 本仓库程序化生成的原版角色，复用动作和口型。可从源码重新生成。 |
| `naiwa.glb`、`naiwa-gaga.wav` | [项目自制的静态奶蛙](https://github.com/WhiteChristmas/Space-Agent-Companion/blob/676ea0a/README.md)与合成口头禅。模型库仅收录模型。 |
| `*-portrait.glb` | 两端本机加载的可选形象。保留 Git 忽略规则。不要提交这些工作副本或公开附带它们的安装包、构建目录和截图。单独整理的公开版本见下表。 |
| 本地参考音频、模型权重、录音与语音样本 | 保存在被 Git 忽略的本地目录。仅使用有权使用的文件。 |

<a id="model-library"></a>
## 公开模型库

[Space Agent Companion Models](https://github.com/WhiteChristmas/Space-Agent-Companion-Models) 集中管理三个角色。[第一批](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/tag/models-v56)含大肥鱼、青绿龙娘与静态奶蛙。[第二批](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/tag/models-pack-02)含白龙娘和精修奶蛙，可[一次下载八个模型](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/releases/download/models-pack-02/companion-models-02.zip)。模型与应用分别发布，下载模型不会改变客户端默认资源。

| 角色 | 公开文件 | 使用范围与本机资源 |
| --- | --- | --- |
| [大肥鱼](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/tree/main/whale) | V55 着装动画 GLB、V56 试衣体 Blender 工程与静态 GLB | 基于 [ニケ（Nike）的 VRM](https://github.com/tegnike/deepseek-chan-vrm/blob/main/README.zh-CN.md#使用条款)。原作「溟月」为上善无形，女仆设计为 ZipZipPipe。Space Agent Companion 修改了造型、骨骼、权重和动作。公开改作沿用 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh-hans)，保留署名、链接和修改记录，限非商业使用。 |
| [龙娘](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/tree/main/dragon) | 青绿龙娘、白龙娘头显版与电脑版 | 白龙娘由 ZipZipPipe 设计，3D 改编来自 [AI Girls 3D](https://github.com/dora2114/ai-girls-3d/blob/main/NOTICE.md)。保留署名和原始 AIGC 标记，限非商业展示。 |
| [奶蛙](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/tree/main/naiwa) | 静态奶蛙、精修动画六款 | 精修版基于 [gyz6666 的网格](https://github.com/gyz6666/naiwa-static-model)。[上游模型条款](https://github.com/gyz6666/naiwa-static-model/blob/main/LICENSE.md)限学习、练习和非商业使用。网页代码的 MIT 许可不适用于模型。 |

第二批依据发布方确认的单独授权公开八个改作文件。上游通用条款没有向所有人授予再分发许可。后续重新打包或用于其他项目时应核实适用范围。大肥鱼的许可不扩展到其他角色或应用代码。

发布时从已核对来源的版本导出副本，清除本机路径、无关参考和临时数据，随文件保留[署名与修改说明](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/blob/models-pack-02/CREDITS.md)、许可和校验值。下载后可核对[第一批 SHA-256](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/blob/models-v56/SHA256SUMS.txt)或[第二批 SHA-256](https://github.com/WhiteChristmas/Space-Agent-Companion-Models/blob/models-pack-02/SHA256SUMS-02.txt)。工作母版、原始参考、音频、凭据、日志和应用构建产物仍保留在本机。

## 原版龙娘骨骼预览

原版青绿龙娘使用 26 个关节，41 段身体动作和独立口型层。以下构建开关只切换龙娘资源，不影响其他角色，不删除本地文件。普通构建仍优先使用可选的白龙娘。

```powershell
uv run --project bridge python tools/animate_naiwa.py dragon
.\gradlew.bat -PoriginalDragon=true assembleDebug assembleDebugAndroidTest
powershell -ExecutionPolicy Bypass -File desktop/build.ps1 -OriginalDragon
```

在[模拟器验收命令](TASKS.md#portrait-qa)中使用 `-e portrait originalDragon` 检查展翅动画。执行 `node --test tools/project.test.mjs` 可检查两臂、手、发束、翼、尾部的绑定和新增关节的循环轨道。

## 干净构建核对

按[开发手册](DEVELOPMENT.md)在干净检出中完成两端构建，再运行[打包检查](tools/check_build_outputs.py)。本次调试构建核对结果如下。

| 输出 | 实际内容与比对依据 |
| --- | --- |
| Android APK | 清单版本 6.1.0（36），应用 ID 与 Gradle 一致。`assets/` 中的 `box.usdz`、`naiwa.glb`、`naiwa-gaga.wav`、`whale.glb`、`dragon.glb` 均与 Git 提交内容逐字节一致。 |
| Windows | EXE 文件版本 6.1.0.0。桌面 `avatar.glb` 对应 `naiwa.glb`，另两个模型与原版同名，三者均核对文件内容。桌面脚本会将本地肖像复制为普通文件名，仅看名称无法区分。 |

本次未发现额外的本地肖像、参考音频、配置和数据库文件。检查覆盖 APK 资源、常见敏感文件名和桌面运行文件清单，不分析任意编译代码内嵌的数据。桌面构建缓存 `sdk/`、`sdk.zip` 和编译输入 `Version.cs` 不属于运行文件。不要直接分发整个构建目录。检查通过不能证明已取得再分发许可。公开发布前仍需核实奶蛙素材、示例资源 `box.usdz` 及第三方依赖的使用条件。个人肖像和参考音频继续只留本机。

## 本地形象署名

- DeepSeek 鲸鱼女仆。原型来自[上善无形](https://space.bilibili.com/4456176)，女仆装及 DeepSeek 设计来自 [ZipZipPipe](https://www.pixiv.net/users/18604994)。[原作视频](https://www.bilibili.com/video/BV1tE9XBbErS/?t=5)。模型馆按 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) 分享，保留署名、非商业、相同方式共享和修改标记。
- **VRM 1.0 高精版（当前大肥鱼优先方案）**：[tegnike/deepseek-chan-vrm](https://github.com/tegnike/deepseek-chan-vrm)（3D 模型作者：ニケ / Nike，基于 Charakuru 制作，CC BY-NC-SA 4.0）。含 66 个分离网格、6 张 4K 贴图、229 个蒙皮关节、40 条发丝/裙摆/尾巴/丝带骨架、真实 3D 口腔与 23 个面部形态键（约 9.2 万三角面）。本地放置于 `build/portraits/DeepSeek-chan.vrm`（被 Git 忽略）后运行 `node tools/prepare_portraits.mjs --whale`（及 `--desktop`）生成干净 PBR GLB，保留 `--tripo` 回退旧管线。

P3 在原有 66 个蒙皮网格之外加入一个独立的半透明接触阴影，共 67 个网格。两端都需重新导出后再执行检查。材质生成见 [vrm_surface.mjs](tools/vrm_surface.mjs)。使用 glTF 的可选方向性高光和织物光泽扩展。渲染器忽略扩展时仍有基础色、粗糙度、法线和顶点遮蔽。袜口和虹膜光泽按贴图区分。阴影位于角色局部坐标，不申请环境感知权限。

无需私有模型即可执行 `node --test tools/vrm_surface.test.mjs`。完整双端验证使用 `node tools/check_portraits.mjs`，再分别运行下方的动作和物理检查。
- GPT 白龙娘。设计来自 ZipZipPipe 的[《AI 娘化》](https://www.pixiv.net/artworks/148186519)与[原作视频](https://www.bilibili.com/video/BV1tE9XBbErS/?t=23)。上游模型馆要求署名和非商业展示，本项目两个公开改作版本的说明见[模型库](#model-library)。
- 3D 改编来自 [AI Girls 3D v1.0.0](https://github.com/dora2114/ai-girls-3d/releases/tag/v1.0.0)，由 Tripo 辅助生成。参见[上游署名与条件](https://github.com/dora2114/ai-girls-3d/blob/main/NOTICE.md)。本地处理做几何减面、法线和朝向调整，保留原贴图与生成器标记。大肥鱼结合用户提供的全身参考加入蒙皮与动作，改作沿用 CC BY-NC-SA 4.0。白龙娘依据用户提供的 GLB 添加骨骼、蒙皮、动作与头显遮蔽，沿用上游展示条件。无官方合作关系。

## 本地准备

从上游取得适用的 `deepseek-classic.glb` 和 `chatgpt-classic.glb`，放入 `build/portraits/`。在仓库根目录运行以下命令。脚本仅接受对应版本校验值匹配的文件。

```powershell
npm.cmd install --prefix build/portraits --no-save --ignore-scripts --no-audit --no-fund meshoptimizer@1.3.0
node tools/prepare_portraits.mjs
node tools/prepare_portraits.mjs --desktop
node tools/check_portraits.mjs
git check-ignore app/src/main/assets/whale-portrait.glb app/src/main/assets/dragon-portrait.glb
```

大肥鱼两端均不设三角形总数上限。Blender 候选按[完整几何导出流程](CHARACTER_ART.md#whale-full-geometry)制作。旧 Tripo 大肥鱼仍可按历史目标简化，目标只用于控制简化程度。白龙娘保留原有头显 12 万、电脑 32 万的项目检查。仅构建头显版时可跳过第二次生成和双端检查。桌面版输出到 `build/portraits/`。双端检查核对文件摘要、贴图、索引、法线、动画和头显版面部采样区顶点数。采样区仅适用于上述固定版本，无法代替目视验收。

本地大肥鱼有 65 个关节（含 `Spine`、`BackHairL`/`BackHairR`、`LeftElbow`/`RightElbow`/`LeftHand`/`RightHand`、拇指两段、其余手指各三段指骨、3D 上眼睑 `EyelidL`/`EyelidR`、三段父子腿骨及 8 骨骼 2 层径向裙摆），白龙娘有 17 个。大肥鱼有 33 段身体动作（含 `Root`、脊柱、后发、手指与 6 根腿骨复位轨道，61 通道）及 4 个面部控制层 `jawLevel`、`blinkLevel`、`gazeLevel`、`gazePitch`；白龙娘有 33 段身体动作与 3 个面部控制层。大肥鱼拆分为 5 个共享顶点材质：`body`、`WhaleCloth`（桌面端含 128×128 斜纹法线 + `KHR_texture_transform` + `KHR_materials_sheen`；头显端对齐 `body` 的 `0.42/0.58` 无条纹无 sheen）、`WhaleStocking`（[whale_legs.mjs](tools/whale_legs.mjs) 重建双腿、过膝白袜与连续水密骨盆-腰腹内芯 `y=0.396..0.605` + 非流形清理/安全内腔封盖，256×256 过膝白袜、浅色罗纹袜口、纯白棉质内裤与腰腹肤色共用贴图）、`WhaleHand`（[双手重建与指骨](tools/whale_hands.mjs)）与 `WhaleEyelid`（[whale_eyelids.mjs](tools/whale_eyelids.mjs) 弧形 3D 上眼睑 + 睫毛贴图）。瞳孔骨骼驱动贴图所在的面部网格。两端重新生成并重建后生效。旧版无动画文件仍可静态显示。

两个生成命令均可加 `--whale` 只生成大肥鱼。以下 8 骨骼裙摆检查仅适用于旧版 Tripo。生成两档后可单独检查日式跪坐（`sitSeiza`）。脚本每秒采样 48 次，按四元数球面插值还原蒙皮，检查左右腿及鞋、前臂及手部、8 骨骼径向裙摆之间的三角形相交、裙摆外扩、`f224` 站直复位与地面高度。另对 32 段站姿动作采样，检查双手、袖口、上身、后发、裙摆及指间相交，核对挥手高度及指尖间距。检查跪坐中段手部间距及站姿两端与听、说、挥手的 54 个混合姿势。不覆盖混合接缝、未分离的发束、指根共用网格、采样点之间的瞬时穿插或设备运行时调度。

```powershell
npm.cmd install --prefix build/seatqa --no-save --ignore-scripts --no-audit --no-fund three@0.188.0 three-mesh-bvh@0.10.1
# 当前 VRM 版，分别检查两端生成物
node tools/check_portraits.mjs
node --test desktop/whaleBehavior.test.mjs
node tools/check_vrm_motion.mjs
node tools/check_vrm_motion.mjs build/portraits/whale-desktop.glb
node tools/check_vrm_motion.mjs app/src/main/assets/whale-portrait.glb --overlays
node tools/check_vrm_motion.mjs build/portraits/whale-desktop.glb --overlays
# 加入动作切换惯性、发束和裙褶碰撞，替换路径可检查桌面模型
node tools/check_vrm_motion.mjs app/src/main/assets/whale-portrait.glb --dynamics
node tools/check_vrm_motion.mjs app/src/main/assets/whale-portrait.glb --overlays --dynamics
# 仅旧版 Tripo
node tools/check_whale_seat.mjs
```

P1、P2 版大肥鱼导出 44 段动作和 4 层控制。更新生成脚本后需重新生成头显与桌面两份 GLB。旧模型缺少新动作时沿用已有动作，缺少完整五元音时保留原口型控制。生成物和预览图只保存在本机。

新版 VRM 导出器会合并相同蒙皮和材质的头发，保留 10 个蒙皮网格和 1 个接触阴影网格。必须先生成头显版，再生成桌面版并校验两端摘要。可运行 `node --test tools/vrm_hair.test.mjs tools/vrm_surface.test.mjs` 检查边界、权重、缓冲区重排和虹膜明暗。

VRM 脚本检查过膝袜贴图、跪坐最低点以及前臂和手与对侧、头发、头部、躯干、裙摆、腿部的相交和腿裙相交。按主导骨骼划分完整三角形，每段检查关键帧、半帧和 8 个待机切入样本。加上 --overlays 后另测左右 28°、俯仰 15° 与多档提拉和侧拖组合。混合接缝、指间、面部形态键、连续运动与设备上的实际响应仍需人工检查。

白龙娘的头显版在生成时从 48 个方向计算环境遮蔽，结果存入顶点颜色 `COLOR_0`，仅影响漫反射。面部遮蔽强度平滑减弱，避免刘海下方过暗。遮蔽颜色跟随顶点移动，不会随动作重算。模型更换后要重新检查。公开仓库可用 `node --test tools/portrait_shading.test.mjs` 在合成几何体上检查遮蔽，无需下载角色。

随后按[开发手册](DEVELOPMENT.md)重建两端。桌面打包按角色核对两份文件的 SHA-256，配对失败则使用头显版，缺少本地形象时使用原版。VR 在加载失败时回退到原版。准备公共构建时使用干净检出并核对资源，不要从个人工作区直接发布。


### 手臂动作

[手臂求解器](tools/whale_arms.mjs)在生成 GLB 时按手腕目标、肘部弯曲方向和手掌朝向计算关节旋转。动作沿用原片段名，头显与桌面无需额外求解。棉袖和手掌使用分开的碰撞分组，手指检查只比较不同指头上不含共用指根的完整三角形。

可用 `node --test tools/whale_arms.test.mjs` 验证两臂末端位置、朝向、连续性和回到待机的姿势，无需本地模型。改动后还需用两档本地模型运行 `node tools/check_portraits.mjs` 与 `node tools/check_whale_seat.mjs`。

## 大肥鱼立绘重制研究版

V22 起以 [Blender 源工程](CHARACTER_ART.md) 为正式美术母版。以下命令属于旧版导入与回归检查流程，重新生成旧稿不会同步新工程的手工修改。

对照[鲸鱼女仆立绘](https://xn--pssy23gqgbz2d718b.com/works/deepseek202610170005.html)，使用上面的本地 Nike VRM。在仓库根目录运行以下命令。产物仅供本地审阅，保留原署名和许可，不覆盖默认模型。再次生成前把手工编辑的工程另存为其他名称。

```powershell
node tools/prepare_whale_study.mjs
node tools/check_vrm_motion.mjs build/portraits/whale-study.glb --dynamics --face --turns --gaze --digits --hem --stance --arms --fingers --expression --physics
node tools/check_vrm_motion.mjs build/portraits/whale-study.glb --dynamics --overlays
# V20 额外检查。让三个说话片段的四个关节同时达到重音最大偏转，检查碰撞。
node tools/check_vrm_motion.mjs build/portraits/whale-desktop.glb --dynamics --emphasis
node tools/check_vrm_motion.mjs build/portraits/whale-desktop.glb --dynamics --overlays --emphasis
& 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe' -b --factory-startup --python-exit-code 1 -P tools/whale_study.py
```

结果为 `build/portraits/whale-study.glb` 和 `build/portraits/whale-study.blend`。先在桌面核对正面、侧面、斜侧面、闭眼和张嘴，再决定是否接入默认导出。

07 版由 `tools/whale_face_paint.mjs` 为脸与唇周生成共用的 512 × 512 贴图。脸、虹膜与口腔使用 `KHR_materials_unlit`，头饰和耳鳍保留原纹理。全身画面较 06 版多一次绘制。换渲染器时需检查无光照材质支持、顶点色和纹理的色彩空间。

`--physics` 用于研究版 19 的基础动作检查，不能和 `--overlays` 同用。验证双层头发弹簧（8 束中段 + 8 束发梢）、7 处耦合裙褶弹簧与 12 个碰撞胶囊（2 躯干 + 10 四肢），转头时发梢位移大于中段 `1.15×`，且相邻裙褶位移能通过耦合环传递。`--dynamics` 同步校验 `23` 弹簧点与 `12` 胶囊。

`--expression` 用于研究版 18 至 19 的基础动作检查，不能和 `--overlays` 同用。验证 `idle`、`listen`、`talk` 包含活跃眉眼/微笑微表情轨道与闭环连续性，`talk` 不烘焙 `EA_blink`，并验证 `GazeExpressionController` 的眼→头→上身三段滞后顺序。

`--fingers` 用于研究版 17 至 18 的基础动作检查，不能和 `--overlays` 同用。验证双手全部 30 根指骨在 `idle`、`talk`、`wave`、`wink` 中均有旋转轨道，拇指最大活动角 `≥ 3°`，四指近端弯曲差异 `> 2°`，且 `idle`、`talk`、`wave`、`wink`、`shy`、`offerHands` 中相邻指尖骨骼距离 `≥ 8 mm`。

`--arms` 用于研究版 16 至 17 的基础动作检查，不能和 `--overlays` 同用。验证 `lower_arm_twist.L/R` 叶骨与旋转轨道、肩肘静态权重跳变（`< 0.45`）、8 个典型动作中的肩部边拉伸（`< 6.5×`）、肘部边拉伸（`< 2.2×`）与袖口/腕部截面半径保留率（肘部 `≥ 0.85`、手腕 `≥ 0.87`）、合成 `±90°` 翻掌扭转半径保留率（`≥ 0.92`）以及 `wave`/`cheer` 锁骨联动抬升（`≥ 6°`）。

`--stance` 用于研究版 15 至 16 的基础动作检查，不能和 `--overlays` 同用。对 `idle`、`listen`、`talk` 全部采样帧与半帧检查：鞋底顶点（`y ≤ 0.055 m`）三维滑动小于 `0.5 mm`，鞋领与脚踝顶点滑动小于 `2.5 mm`，鞋底最低点不低于地面 `-1 mm`，骨盆横向重心移动不小于 `15 mm`，双膝保持前弯（`1–30°`，零翻转）且骨盆与胸廓滚转符号相反。

`--digits` 用于研究版 12 至 16 的跪坐中间帧。它包含袖口和掌部检查，将掌部最近间距上限收紧到 18 mm，并对两手的每根手指单独检查。每指距裙面最近的顶点应大于 2 mm 且小于 10 mm。旧稿复测可换回 `--lap`。

`--hem` 用于研究版 11 至 16 的基础动作检查。按模型坐标将跪坐中间帧的裙面分为前方（z > 0.65 m）、后方（z < −0.15 m）和其余左右两侧。每区最低点须不低于地面且离地小于 12 mm。局部褶皱仍需侧面目视复核。

`--lap` 用于研究版 10 和 11。单独运行基础动作检查时启用，不能和 `--overlays` 同用。在跪坐片段中间帧，按材质与最大骨骼权重区分左右袖口、掌部和四指（不含拇指），取各组顶点到裙面的最短距离。各组须大于 2 mm，袖口、掌部和四指须分别小于 15、30 和 10 mm。此检查只能发现明显悬空或间距过小，不能证明整只手贴合。

`--face` 适用于研究版 04 至 16。它在导出的头部网格上，从下巴到脸颊依次取 1424、1436、1448、1460、1472 mm 五个水平截面，检查静止姿态和逐一启用的 23 个表情。输出的五对数字是静止时左右半脸宽度，单位为毫米。04 至 12 版使用原始基准，13 版起按导出标记改用半宽 18、36.4、50、61、66.3 mm 的收窄下颌基准，允许半宽偏差小于 1 mm，要求描线在截面上比皮肤向外多 0.15 至 2.5 mm。主动调整脸型时，先复核同机位渲染，再决定是否更新 `tools/whale_profile.mjs` 的基准。

同一命令还会在 `talk` 的每个面部关键帧上叠加桌面预览口型，分别检查睁眼、半闭眼、闭眼。检查唇部中线两侧 1 mm 内的顶点，完全眨眼引起的位移须小于 0.1 mm，五个元音单独启用时均须能让上下唇向相反方向各移动超过 1 mm。该检查无需采音，未覆盖所有中间帧或头显实时语音，立绘相似度仍需目视复核。

从 07 版开始，`--face` 还会从正面检查双眼闭合、左眼眨眼和右眼眨眼。每只闭眼由内向外取九个位置，沿竖直方向每隔 0.5 mm 检查一次脸部最外层，至少连续三次命中深色睫毛才通过。此项不覆盖转头和半眨眼的中间帧。

`--turns` 用于研究版 06 至 16 的转头检查。以约 65 cm 的视距和 64 mm 的视点间距，在俯仰角 −15°、0°、15° 下各模拟 61 帧。头部在 ±28° 内往返并回正，同时采样水平追视和发束惯性。每个视点向两眼各投射九条视线，若到达虹膜前先遇到头发或刘海描线，则报告首个受影响的帧和顶点并返回失败。此项仅检查发束遮挡，不评判眼皮遮挡或其他视距下的效果。复查旧版时可省略此项。

08 版新增 `--gaze`。在约 65 cm 的距离，按水平 −28°、0°、28° 和俯仰 −15°、0°、15° 各取左右两个视点，间距 64 mm。水平和垂直追视各采五档，读取导出文件里的眼球平移与旋转轨道。睁眼时每只眼睛的九个检查点须至少能看见六个，其中必须包含瞳孔中心。双眼闭合和左右眨眼时，检查闭眼侧虹膜、眼白的顶点、边中点与三角形中心是否藏在眼皮或睫毛后。眼白不随眼球移动，每个视点只按闭眼表情检查一次。输出的外露计数是采样命中次数，同一位置可能多次命中。07 版可用于复现旧问题。检查不包含头发、眼皮半闭的过渡帧及其他视距。
