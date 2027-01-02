# 角色制作手册

**Blender 是 Space Agent Companion 的正式角色制作工具。** 从大肥鱼 V22 开始，角色美术修改以分版保存的 `.blend` 工程为准。PICO Spatial SDK 负责头显运行，Three.js 负责桌面预览。V20 和 V21 的语音响应、自动选动作仍由客户端执行。角色研究编号独立于应用版本。

## 文件与协作

| 内容 | 本机位置 | 用途 |
|---|---|---|
| 初始参照 | `build/portraits/whale-desktop.glb` | 首次迁移时读取，保留来源、署名、许可和校验值 |
| 首版母版 | `art-local/whale/v22/whale-v22.blend` | 首次迁移时的网格、骨骼、动作和正交相机 |
| 素体母版 | `art-local/whale/v56/whale-v56.blend` | [赤脚动作和独立鞋内足形](#whale-v56)，供造型与动作评审 |
| 着装母版 | `art-local/whale/v55/whale-v55.blend` | 在副本中修改服装、权重和修正形态键 |
| 原减面版本 | `build/portraits/v30.3/` | 保留早期头显几何、预览图及测量记录 |
| 双端评审包 | `build/portraits/v55/` | [V55 双端候选](#whale-v55)、测量记录与本机试装包，未替换稳定模型 |
| 旧研究工程 | `build/portraits/whale-study.blend` | 旧脚本可重建，仅供查阅 |

工程、贴图、模型、录音和评审图只留在本地。仓库提交制作工具、测试、文档和允许公开的数值记录。私人资源的使用条件见 [ASSETS.md](ASSETS.md)。协作者先确认素材授权，再通过获准渠道取得对应版本的工程。仅从公开代码不能还原私人美术修改。

### 修改一版角色

1. 首次迁移用 Blender 5.3 从本地 V19 模型建档。已有工程时直接打开，不重新导入覆盖。后续以最近验收的工程为起点，用「另存为」建立新版本，保留上版。
2. 使用米制和 Z 轴向上。检查脚底地面、骨架变换与左右方向。用同一姿态、同一正交比例拍正面、右侧和背面。原画是侧身提裙姿态，不能直接按其投影推导身体厚度。
3. 比例调整先用独立形态键，保留 Basis。对比权重 0 和 1 的结果。检查领口、腋下、腰封、裙腰和袖口接缝，避免单独缩放骨架或只改一个网格。编辑动作前复制原动作，记录时长、循环与接触帧。
4. 服装从腰口到下摆保持连续。围裙、里布和衬裙可分层建模，共用腰口锚点和裙骨，允许下摆相对滑动。检查内外法线、翻边、花边与缝合处，保留腿部活动空间。禁止用封底圆片遮挡结构问题。
5. 保存并重新打开工程，核对贴图打包、骨骼、表情、动作和相机。记录已知问题与未测项目，再交给下一位协作者。

### V22 本地操作

在仓库根目录使用 PowerShell。仅首次建档执行 `create`，它会在工程旁保留一份 `source-v19.glb`，遇到已有母版则停止。已有母版直接从第二个命令块开始。

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe' -b --factory-startup --python-exit-code 1 -P tools/whale_blender.py -- create
```

在 Blender 的「物体数据属性 → 形态键」调整 `Body` 的 `V22 Bodice and sleeves` 和 `Spring_59_skirt` 的 `V22 Skirt silhouette`。0 为原版，1 为初稿。保存后重新读取磁盘工程，检查来源摘要和资源完整性，生成 `review.json` 与 `whale-v22.glb`。

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_blender.py -- review
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_blender.py -- candidate
if ($LASTEXITCODE) { throw '候选生成失败，请勿使用目录里的旧文件' }
$model = 'build/portraits/v22/whale-v22.glb'
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --digits --hem --stance --arms --fingers --expression --physics
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
```

V22 的候选工具仅把这两个形态键的位移和对应法线变化写入原模型副本。逐个核对被三角形引用的基准顶点，容差 0.002 毫米。其余网格、权重、材质和动画沿用原文件。V23 改拓扑前必须建立支持新网格的导出和回读检查，避免遗漏编辑内容。

### V23 外裙侧缝

先保留配套的 V22 母版与候选。首次运行 `create` 会从母版另存 `art-local/whale/v23/whale-v23.blend`，不会覆盖已有 V23。打开这个文件，在裙装上调整 `V23 Front drape` 控制前摆向前展开和上提的幅度。权重归零仍保留缝合面。需要对比旧拓扑时直接打开 V22。

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_tailor.py -- create
# 后续保存母版后只重复以下步骤
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_tailor.py -- candidate
if ($LASTEXITCODE) { throw '请检查 V22 来源及 V23 拓扑，暂停评审' }
$model = 'build/portraits/v23/whale-v23.glb'
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --digits --hem --stance --arms --fingers --expression --physics
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
```

本次只支持在指定两条侧缝补三角面并编辑前摆形态键。两侧各用 9 条外裙边与 13 条正面裙片边配对。检查原边的相邻面绕序，再从保存的母版读取新增面和 UV，沿用来源的骨骼、动作和顶点色。回读 GLB 后检查接缝拆点位置与权重并记录到同目录的 `review.json`。改变基础顶点顺序、另加里布或修改绑定时须扩展导出器。换版前对照正侧背、跪坐、起身和局部抓取，检查膝前堆褶、接缝拉伸和下摆穿插。

上述两条动作检查会自动识别 V23 候选。查看输出中的 `Skirt seams`，确认 44 条接缝边各有方向相反的两个相邻面，48 对拆点在每次蒙皮后距离不超过 0.001 毫米。超限时按动作名与帧号定位。该检查只跟踪接缝开裂，不能替代褶皱、拉伸和布料自碰撞的评审。

### V24 内衬与衬裙

以 V23 母版和对应候选为一组输入。建档后打开 `art-local/whale/v24/whale-v24.blend`，单独显示 `V24 Lining` 观察腰口、翻边和衬裙。深色内层取自外裙主体的 2,695 个三角面，向内收约 3.5 毫米，腰口 68 点和下摆 121 点折回外层。浅色褶边从下摆向内回卷，与原白色花边叠穿，腿部开口保持畅通。

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
# 仅首次建档
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_lining.py -- create
# 保存后重复执行下列步骤
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_lining.py -- candidate
if ($LASTEXITCODE) { throw 'V24 回读失败，请勿将旧候选作为本次结果' }
$model = 'build/portraits/v24/whale-v24.glb'
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --digits --hem --stance --arms --fingers --expression --physics
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
```

导出仅采纳内衬局部坐标、三角面、法线和 `Cloth` 顶点色。保持顶点顺序与 `outer_vertex` 对应关系。骨骼权重取自 V23 外裙，新增布料作为同一裙装节点的第二组面导出。外裙、绑定和动作沿用 V23。修改这些内容需另行扩展导出器。回读通过后才替换本地候选。

动作报告应包含 48 对原有接缝点和 310 对新连接点。低机位先单看里布，再看完整裙装，最后观察站立、起身、跪坐及抓取时褶边与腿、地面和腰口的关系。接缝不分离不代表各层无穿插。头显需核对两个材质是否都随骨骼变形，并实测帧时。

### V24.1 躯干基础网格

从 V24 母版及配套 GLB 建档。打开 `art-local/whale/v24.1/whale-v24.1.blend`，在大纲视图中显示 `V24.1 Body foundation` 并用小键盘斜杠单独查看。它复制原下身作为编辑起点，默认隐藏，避免与着装模型重叠。由骨盆处的 20 点开口向上延伸 20 圈四边面，颈部和肩臂尚待接合。蓝色为审形材质。

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
# 仅首次执行
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_foundation.py -- create
# 保存编辑后执行
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_foundation.py -- candidate
if ($LASTEXITCODE) { throw '检查 V24 输入、骨盆接缝和顶点顺序' }
$model = 'build/portraits/v24.1/whale-v24.1.glb'
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --digits --hem --stance --arms --fingers --expression --physics
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
```

保留基础网格的局部坐标系和顶点顺序。候选从骨盆到 1.145 米导出 7 段腰部网格，使用深蓝内搭材质，上沿藏入衣服，底圈沿用 V24 骨盆的位置与权重。其余躯干只在母版中编辑。检查报告的 `waist` 应为 20。顶点重合检查不涵盖衣服与身体穿插、肩部拓扑或人体比例。

### V24.2 腰背和肩线

首次运行 `fit` 从 V24.1 母版另存 `art-local/whale/v24.2/whale-v24.2.blend`。按上一节方法单独显示基础网格。在形态键中分别调整 `V24.2 Spine alignment` 和 `V24.2 Shoulder slope`。权重 0 可查看旧轮廓，1 为本轮初稿。保持骨盆、腿和颈端原位。

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
# 首次建档
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_foundation.py -- fit
# 保存后只重复以下步骤
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_foundation.py -- candidate-fit
if ($LASTEXITCODE) { throw 'V24.2 导出或回读失败' }
$model = 'build/portraits/v24.2/whale-v24.2.glb'
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --digits --hem --stance --arms --fingers --expression --physics
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
```

`review.json` 记录母版第 6 圈的前后中心和第 16 圈的横向宽度。导出时只在内存中收窄腰部连接网格上方五圈，给既有裙腰及里布留空间。肩部仍只在母版中可见。V24.2 的回归检查在蒙皮后逐帧比较连接网格与上衣、外裙、内衬的三角面，取静止高度 0.90 至 1.25 米范围内及跨越该范围的衣料面片。鲸尾根部属于连接处，不参与衣料检查。此检查不覆盖所有布料层之间的自相交。

### V24.2b 骨盆与腿部轮廓

在上节的 PowerShell 环境执行以下命令。仅首次执行 `legs`。母版在 `art-local/whale/v24.2b/`，可分别查看着装模型和基础网格的 `V24.2b Pelvis and leg contour` 形态键。导出以 Body 的形态键为准。GLB 内部研究编号使用数值 24.21，兼容现有脸型检查。

```powershell
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_limbs.py -- legs
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_limbs.py -- export-legs
$model = 'build/portraits/v24.2b/whale-v24.2b.glb'
```

对该候选重复上节两条动作检查。`review.json` 的 hip 取骨盆高度 901 ± 28 毫米带内的横向跨度，calf 取正 X 侧小腿高度 404 ± 28 毫米带内的跨度。骨架、腿长与鞋口固定。没有从侧身原画推断精确腿长。

### V24.3 手、脚踝和鞋内足部

使用配套的 V24.2b 母版和 GLB。首次建档后打开 `art-local/whale/v24.3/whale-v24.3.blend`。为避免和现有模型重叠，以下研究对象默认隐藏，在大纲视图中逐个显示并隔离查看。

| 对象 | 可编辑内容 | 导出范围 |
|---|---|---|
| V24.3 Hands | 手指、手腕细分点和 Thumb pads 形态键 | 细分点位置和拇指形态键 |
| V24.3 Ankles | 踝部细分点 | 细分点位置，保留鞋口边界 |
| V24.3 Foot.L、Foot.R | 鞋内脚跟、足弓、前掌草模 | 仅母版，未接合到腿部或单独制作脚趾 |

保持原顶点和面顺序。新增点的纹理坐标、法线和最多四个骨骼权重从源边恢复。脚部草模的足弓和鞋内空间仍需单独核对。导出不采纳手工重刷的权重或新拓扑。

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
# 仅首次建档
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_extremities.py -- create
# 保存后复测
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_extremities.py -- candidate
if ($LASTEXITCODE) { throw '请核对 V24.2b 来源和细分点顺序' }
$model = 'build/portraits/v24.3/whale-v24.3.glb'
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --digits --hem --stance --arms --fingers --expression --physics
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
```

### V24.31 足踝接合与手腕权重

从 V24.3 母版和候选建档。打开 `art-local/whale/v24.31/whale-v24.31.blend`，在大纲中单独显示 `V24.31 Joined feet` 或 `V24.31 Hands`。旧研究对象留作对照，避免同时显示。每只脚从 18 条开边连接到足弓和前掌。当前前掌适配封闭鞋，脚趾仍为整体。

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
# 仅首次建档
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_joints.py -- create
# 保存后回读
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_joints.py -- candidate
if ($LASTEXITCODE) { throw '核对来源版本、足部边界与手腕弯曲检查' }
$model = 'build/portraits/v24.31/whale-v24.31.glb'
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --digits --hem --stance --arms --fingers --expression --physics
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
```

保持顶点顺序和 `source_index` 属性。候选采纳手部权重、足踝下段位置与新足部的权重，保留鞋面和原骨架。脚踝贴图拆点同步使用同一位置和权重。导出时检查足部静态自相交、鞋面相交、边界绕序及左右手腕正负 40° 单独弯曲时的边长变化。动作检查逐采样核对鞋和足部三角面，同时复查站姿滑动、手腕半径和衣料接缝。单关节测试不能代替组合动作和头显观察。

### V24.32 腕部体积与趾部

从 V24.31 工程建档，保留旧工程。继续使用上节两个研究对象的名字。右腕按自身关节位置重新分配手与前臂扭转骨的权重，左右脚各有五条连接前掌的趾部网格，共用原有前掌骨。后跟在鞋口以下做两轮局部平滑。使用上节两个动作检查命令复测新候选。

```powershell
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_digits.py -- create
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_digits.py -- candidate
$model = 'build/portraits/v24.32/whale-v24.32.glb'
```

### V24.4 试衣体与服装分件

从 V24.32 母版和同版候选建立 `art-local/whale/v24.4/whale-v24.4.blend`。已有工程时跳过 create。

```powershell
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- create
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- probe
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- candidate
$model = 'build/portraits/v24.4/whale-v24.4.glb'
```

- 在大纲视图显示 `01 Fitting body` 下的隐藏对象，单独查看 8,164 点、14,842 面的试衣体。静止时只有颈口 20 条开放边。头部保留独立表情网格。试衣体不导出。
- `02 Wardrobe` 包括上衣与袖子、鞋、扣件、袖饰、腰片、外裙和内衬。`03 Visible skin` 保留可见皮肤与腿袜。候选按原有材质分组导出，保留 231 根骨与 48 个动作。
- 只在编辑模式移动顶点，保留拓扑和 `source_rest` 属性。导出器以导入时的位置为基准写回位移并旋转法线。权重、材质和骨架沿用原候选。不要直接用 Blender 通用导出覆盖候选。
- probe 用未改动的母版，在内存中移动外裙一个点并复测双臂从平举向下转动。0°、30°、45°、50°、55°、60°、65° 未检出试衣体自相交。67° 有 11 对，75° 有 284 对，包含手与髋部接触。此项独立于穿衣候选的动作回归。

### V24.41 收臂

上节三条 Blender 命令中在操作名之前加 `--v24.41`，如 `-- --v24.41 probe`。独立从 V24.32 构建，0° 至 60° 每 5°、61° 至 75° 每度检查一次，要求至 72° 无自相交。

### V24.5 足部和碰撞

V24.42 是鞋内足部中间工程，从 V24.31 重建并复用右腕修正。大趾加宽，趾根沿弧线错开，五趾仍共用前掌骨。弧形足弓与后跟按现有鞋的坡度制作。V24.5 在此基础上重新装配 V24.41 的肩臂和服装分件。工程已存在时跳过对应的 create。

```powershell
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_digits.py -- --fit create
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_digits.py -- --fit candidate
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.5 create
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.5 probe
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.5 candidate
$model = "build/portraits/v24.5/whale-v24.5.glb"
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --lap --hem --digits --stance --arms --fingers --expression --physics
node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
```

电脑和头显端使用 4 个躯干与颈部胶囊、两侧各 8 个肢体胶囊。躯干和颈部只影响头发，肢体同时影响头发与裙摆。缺少趾骨时跳过对应脚部胶囊。弹簧位移仍有上限，深度穿插可能残留。动作检查覆盖鞋内足部、腰片和接缝，不能证明全身网格无自相交。试衣体下放双臂 73° 时仍有两对面相交。

### V24.51 贴身收臂

沿用 V24.42 足部工程，按上节顺序运行 whale_wardrobe.py 的 create、probe、candidate，将版本开关换成 `--v24.51`。运行两条动作检查时将模型设为 `build/portraits/v24.51/whale-v24.51.glb`。

试衣体把腋下权重过渡范围向肘部延长 5 毫米。左右上臂分别驱动 Elbow clearance 辅助对象，根据局部摆动角在约 66° 至 76° 之间平滑增加前臂外展，最多 3.6°。检查时保留辅助对象和骨骼约束。原动作通道不变，导出器不传递 Blender 约束。

probe 每四帧及动作末尾检查修正是否误触发，随后单独检查收臂。双侧测试覆盖 0° 至 60° 每 5°、61° 至 77° 每度，要求到 76° 无身体网格自相交。增加单侧 75°、另一侧 0° 或 45° 的左右互换及复位检查。此项不涵盖手掌与每件服装之间的相交。

### V24.52 穿衣收臂

从 V24.42 足部工程重建。使用 V24.5 一节中的三条 whale_wardrobe.py 命令，将版本开关替换为 `--v24.52`，检查模型改为 `build/portraits/v24.52/whale-v24.52.glb`。已有工程跳过 create。

上臂修正从原始局部四元数计算，前臂修正读取调整后的上臂摆角。避免让上臂约束读取自身的最终姿势。输入 77° 时肩部回调约 8.93°，肘部外展约 11.08°，实际姿势未达到 77°。修正基于这套衣服调节，换装后需要重新校准。

probe 使用静止网格的横向坐标选择手部、前臂衣袖和袖饰，在变形后检查这些区域与外裙的面相交。另记录手部顶点到外裙的最近距离，该数值不等于任意两面之间的最短距离。四个穿衣动作每四帧加末尾采样，不能覆盖全部帧或头显实时物理。候选 GLB 不含该 Blender 约束。

### V24.53 试衣体轮廓与肩部变形

沿用 V24.42 足部工程和 V24.52 操作顺序，版本开关改用 `--v24.53`，候选为 `build/portraits/v24.53/whale-v24.53.glb`。试衣体保留原对象名。将部分三角面合并为四边面，细分躯干和四肢，平滑肩、骨盆与腿部过渡。保留手指、脚趾和颈口。新母版试衣体为 13,762 点、20,109 面。

启用保持体积蒙皮，左右 Deltoid 形态键随上臂局部摆角变化。probe 在双臂下放 54° 时，取高度 1.26 米、距中线 98 毫米以外的交点，测量各侧横向跨度，回归范围为 55 至 79 毫米。这个值用于比较同姿势的变形，不代表臂围。

另检查四个动作中段的试衣体自相交，肩区出现相交即失败。其余部位单独记录，待机、鞠躬、招手、跪坐分别有 52、70、84、154 对相交面。面数随拓扑变化，不能直接用数量评价跨版穿插严重程度。衣裙检查和试衣体检查各自独立。

### V24.54 手指和跪坐接触

沿用 V24.42 足部来源和 V24.5 检查参数。已有母版时跳过 create。

```powershell
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.54 create
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.54 probe
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.54 candidate
$model = 'build/portraits/v24.54/whale-v24.54.glb'
```

- [接触修正](tools/whale_contacts.py)按当前网格的指根位置与腰口顶点编号工作。重排顶点或更换来源后需重新标定。导出保留腰口 20 个连接点。
- Blender 试衣体用左右独立的膝后形态键，穿衣候选使用线性蒙皮，膝后修正更早介入。仅在双膝同步的 sitSeiza 动作中写入共享 KneeFold 轨道。躯干修形和肩肘约束留在母版。
- probe 检查四个动作的 115 个试衣体采样及外裙接触。candidate 在覆盖候选前重新导入临时 GLB，按 Blender 整帧和末尾检查待机、鞠躬、招手、跪坐共 441 个采样。检查范围是静止网格横向距中线超过 0.62 米的手部，以及 0.16 至 1.08 米高的腿袜和腰口。排除共点及 UV 拆点邻面。结果不涵盖所有动作、帧间混合或头显实时物理。
- 重新导入带形态键的 GLB 时 Blender 会把 Body 变为父节点。以原 GLB 网格名找到蒙皮对象，仍需验证 231 根骨、48 个动作和原始三角面数。

<a id="whale-review"></a>
## 大肥鱼 V24.54 质量评审 · 2027-01-02

**当前处于穿衣模型的变形和接触验证阶段。** 桌面全身图能看清鲸尾、渐变长发和女仆裙的轮廓。要达到本项目对专业二游角色的要求，还要分别通过原画造型、连续表演和头显近看三项评审。三项均未定稿，不能用骨骼数、通过的采样数或版本号换算完成率。

### 评审对象

| 对象 | 本轮核对结果 | 适用范围 |
|---|---|---|
| Blender 试衣体 | 13,762 个顶点、20,109 个面，颈口保留 20 条开放边，表情头部独立 | 检查身体和服装贴合。试衣体、肩肘约束及肩部修形留在母版 |
| 穿衣候选 `whale-v24.54.glb` | 134,399 个三角形、231 根骨骼、23 个面部形态键、44 段动作和 4 条控制动画 | 手部和腰口修正已导出。膝后压缩只写入 `sitSeiza` 的 `KneeFold`，需检查中断恢复 |
| 本机头显打包输入与桌面参照 | `app/src/main/assets/whale-portrait.glb` 和 `build/portraits/whale-desktop.glb` 各 119,038 个三角形 | 用于对照。不能据此判断头显上已安装的资源版本 |

本轮候选 SHA-256 为 `0b1d8c3515c181c6d8f6cef599f1f66cadddf6b0a427b2a05ccacca57be9d772`。核对同目录的 `review.json` 后再比较图片。重新导入候选后，四个动作的 441 个采样在[指定区域](#v2454-手指和跪坐接触)未检出自相交。另有 3,704 个动作采样和 4,670 个叠加采样通过各自的检查。三组检查范围不同，均不能排除两帧之间、跨动作混合或其他布层的穿插。

### 离定稿还差什么

| 评审项 | 目前看到的效果与局限 | 验收方法 |
|---|---|---|
| 造型与原画 | 正面领饰、发束和下颌挨得很近，颈部轮廓不易读。肩腰比例和躯干侧面厚度仍缺定稿依据 | 对齐原画的转身角度和视线，再单列正面、四分之三侧面和侧面。标出下颌、颈根、肩线、腰线和裙幅差异。侧身原画不用于推算正面腿长 |
| 手臂和手指 | 站姿双臂向外张开且近乎对称。招手已修正指间接触，静帧无法说明翻掌和收手是否自然 | 连看放松、抬手、翻掌、收手和打断。检查肩部体积、肘腕折角、手指先后松开及袖口穿插 |
| 裙装和头发 | 侧视前摆仍有尖角，跪坐时围裙横向堆起，后摆局部褶边挤在一起。发束、裙褶已有代理碰撞 | 同机位记录坐下、停留、起身和抓放。从侧后方检查褶边是否翻折、悬空、穿地，发束是否穿肩或突然弹回 |
| 表情与动作 | 具备口型、眼神和自动选动作，待机、倾听和说话已有落脚检查。动作数量无法说明衔接质量 | 录制问候转倾听、长句被打断、跪坐起身。正常速度看重心与停顿，慢放检查嘴型残留、脚滑及关节跳变 |
| 材质与双端性能 | 桌面预览绘制调用仍为 25，渲染器纹理计数从 26 增至 33。尚无此版头显帧时 | 同设备、尺寸、灯光和动作对比旧版与候选。近看眼睑、发梢、蕾丝边和布料明暗，记录加载时间、帧时中位数及 P95、峰值内存和双眼闪烁 |

本地对照用 `views.png`、`model-angle.png` 和 `check.png`。现有跪坐侧图裁掉部分前摆，下一次拍摄需保留完整裙边、尾巴和地面。评审记录附模型摘要、机位、动作、异常帧和修前修后对照，区分目测、脚本检测和真机结果。执行顺序见[任务书](TASKS.md#whale-next)。

### V24.55 前摆轮廓

从 V24.54 母版另存，外裙和内衬共用随高度、横向距离和前后位置衰减的位移。已有母版时跳过 create。导出后按 V24.5 的两条动作检查命令复测。

```powershell
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.55 create
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.55 probe
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.55 candidate
$model = 'build/portraits/v24.55/whale-v24.55.glb'
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_seated_views.py -- $model
```

同目录的 `seated-review/` 保存正面、侧面和后侧面灰模及 `bounds.json`。取跪坐中点，在中线左右各 65 毫米内，比较离地低于 50 毫米和 60–85 毫米两带的最前点。两者前后距离从 17.72 降至 7.83 毫米。本版检查范围为 0–10 毫米，负值表示下沿退到包边后方。对比不同版本先核对文件摘要和每像素毫米数。

两版侧视图在腰带下方均可看到透明缝隙。此处与腰部内层的 20 对连接点分属不同检查范围。静态轮廓不能判断起身时的布料穿插。

### V24.56 前腰接缝

V24.55 的腰带下沿和围裙顶边在静止网格上相距不到 0.25 毫米，跪坐时受不同骨骼牵引而分离。[前腰修正](tools/whale_belt.py)匹配 25 对顶点和 24 条边，让围裙顶边沿用上衣的位置与权重。沿布面向下的前 12 毫米跟随腰带，12 至 35 毫米内逐渐恢复围裙原权重，保留独立服装分件。更换来源后需复核顶点对应、骨骼和布层。

按 V24.55 的命令将版本换为 `v24.56`。已存在母版时跳过 create。对两个版本分别运行 `whale_seated_views.py`，在各自的 `seated-review/` 对比 `belt.png` 和 `bounds.json`。Blender 第 120 帧沿负 X 方向每毫米取样，Y 为 −328 至 −286 毫米，Z 为 403 至 424 毫米。946 条射线中未命中模型的数量由 465 降至 0。该测量只代表指定侧视区域。动作与叠加回归另外检查 `beltAnchors` 的 25 对顶点，最大间距须小于等于 0.001 毫米。

初稿在跪坐第 55 帧出现左侧折边相交。候选回读时对前腰过渡区 118 个三角面检查自相交，排除共享顶点或 UV 拆点的相邻面。调整后四个动作共 441 个采样未再触发。

取母版 `Outer skirt` 的 `belt_band` 属性记录的 71 个顶点，在两版回读网格中选取至少一端属于该组的 189 条边。排除静止长度不超过 2 毫米的短边后，跪坐中点与静止长度之比的第 95 百分位从 2.63 降至 1.86，最大值从 3.12 降至 1.94，最小值从 0.75 升至 0.79。侧缘仍有拉伸，下一轮复查坐下、停留和起身之间的变化。

### V24.57 跪坐裙摆

从 V24.56 母版创建。[裙摆修形](tools/whale_drape.py)在跪坐姿态中同时处理外裙和里布，向外展开侧摆与后摆，按离地高度限制下落量。先避开新增的布层相交，再将位移换回静止网格坐标。母版的两件服装各有一个可编辑的 `SeatedDrape` 形态键，默认权重为零。导出时将位置、法线和权重轨道写入 GLB。只有 `sitSeiza` 使用它，按每秒 24 帧计算，第 52–64 帧逐渐铺开，第 176–188 帧收回。修改骨骼、蒙皮或跪坐时长后需重算。

已有母版时跳过 create。沿用 V24.5 的两条动作回归命令，传入下列候选文件。

```powershell
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.57 create
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.57 probe
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v24.57 candidate
$model = 'build/portraits/v24.57/whale-v24.57.glb'
& $blender -b --factory-startup --python-exit-code 1 -P tools/whale_seated_views.py -- $model
```

- 在 Blender 坐标系以 (0, −0.277) 米为水平中心，每 10° 取一个扇区内裙装顶点的最低高度。第 120 帧 36 个最低点的平均值由 25.93 降至 10.85 毫米，最大值由 60.28 降至 19.66 毫米。详见 `seated-review/bounds.json`。叠加桌面实时运动后最大值为 23.44 毫米。两项验收上限分别为 25 和 26 毫米。
- 回读时分别关闭与开启裙摆修正。两段过渡每半帧取样，另测坐稳中点，共 51 个样本。比较两层网格中不共享顶点的相交三角面对，合并静止位置相同的拆点。各样本均无新增相交对。中点从 4,307 对降至 4,297 对，计数包含花边、装饰与里布的搭接，不能直接等同于肉眼可见的穿模数。
- 此项检查不覆盖实时抓放、任意打断或 PICO 渲染。桌面侧预览绘制调用仍为 25，渲染器纹理计数由 33 增至 35。头显要复核外裙和里布同步、膝后形态键、内存和帧时。

### V24.58 膝前支撑

按 V24.57 的命令把版本换为 `v24.58`。首次创建从上一版读取，已有工程跳过 create。[前褶修正](tools/whale_pleat.py)以原网格编号为准，对 12 个折叠点及对应的侧缝拆点、里布锚点同步微调。仅在坐姿修正中把膝前 110 个支撑点向上托起最多 16.5 毫米，向前推最多 3 毫米，不改围裙、手掌或下摆接地。

- 重新导入后，从第 0 到 240 帧每半帧检查一次。按内衬锚点和侧缝拆点还原外裙主片，外裙和内衬各 2,695 个三角面。坐稳时两层各自的自相交从 10 对、8 对降到零，481 个采样全部通过。统计排除共顶点、花边、包边和装饰，未排除外裙与里布之间仍有穿插的可能。
- 两版各运行一次 `whale_seated_views.py`。在第 120 帧沿负 X 投射 2,112 条射线。每 2 毫米取一列，Y 从 −590 至 −720 毫米，每列沿膝前斜面检查 32 毫米高度。固定窗口透空从 675 条降至 16 条，回归上限 32 条，见 `seated-review/bounds.json` 中的 `apron`。还需检查围裙最前端、斜视和动态抓放。
- 本版开启和关闭裙摆形态键的 51 组对比通过。此检查比较同一版的开关状态。改过静止折褶后，跨版本的布层接触位置会变化。

### V24.59 打断起身

本版沿用 V24.58 工程。桌面和头显从当前播放位置回到较近的站姿端点，避免从第 2.5 秒直接跳到第 7.2 秒。先用 40 至 90 毫秒平滑加速，再分段播放。髋部位移最大的区段降低到 7 倍速。桌面连续收到新请求时，只更新接下来要播放的动作。两端函数均在 350 毫秒内抵达端点，实际显示还受下一帧调度影响。

安装桌面依赖后运行 `node tools/check_whale_exit.mjs build/portraits/v24.58/whale-v24.58.glb`。使用 Three.js 读取候选，在 2.5、3、4、5、6、7.5 秒打断，分别模拟每秒 30 帧和 72 帧。验证两条形态键释放、首帧位移及到达端点，记录退场中最大单帧位移。V24.58 候选在 2.5 秒打断，30 帧模拟首帧尾鳍位移由 173.9 降到 0.6 毫米，裙装由 4.1 降到 2.4 毫米。六个时刻退场的裙装单帧峰值仍有 186 毫米，需验证低帧率观感。此测试未模拟客户端弹簧或 PICO 实际播放。

### V24.60 鲸尾避让

本版从 V24.58 母版继续，V24.59 只改播放逻辑。沿用 V24.57 的命令，将版本替换为 `v24.60`。已有母版跳过 create，运行 probe、candidate、三视图、动作与叠加回归，再运行 `node tools/check_whale_exit.mjs build/portraits/v24.60/whale-v24.60.glb`。

[尾部修正](tools/whale_tail_clearance.py)在 `sitSeiza` 调整三节尾骨的局部旋转，用 `TailLift` 形态键缓和尾根弯折。修正从第 0 帧渐入，第 54 至 186 帧保持，第 240 帧归零。按静止高度在 0.72 至 1 米间平滑衰减，保留腰口。与 V24.58 逐块比对，已有数据中只有跪坐的三条旋转曲线变化，其他 47 个动作及控制片段、蒙皮权重均未改变。导出新增尾部位置、法线和形态键曲线。

- 回读后每半帧检查一次，按静止时三角面中心高度低于 0.50 米划分下摆。第 120 帧尾巴与下摆相交从 325 对降至零。481 个采样中，受检下摆、飘带和头发均未检出穿尾。尾部最大边长与静止长度之比为 1.867，回归上限为 2。
- 尾根仍穿过上层裙身。坐稳时该区域相交由 146 对增至 292 对，包含尾根连接及向上移动的穿出位置。后续需复核连接开口、尾尖重叠和后摆花边下方空隙。桌面预览仍为 25 次绘制、134,399 个三角面，纹理计数从 35 增至 36。尚未测头显三条形态键并用及运行时弹簧碰撞。

### V25 上肢绑定与招手

沿用 V24.57 的 create、probe、candidate 命令，每处版本改为 `v25`。后续各母版逐版创建，运行时改动不另存空工程。[上肢修正](tools/whale_upper_rig.py)在移动的肩线下重算右臂、腕掌方向，让前臂扭转骨分担腕部旋转。左右小指先于其他指头松开，保留既有骨架和蒙皮。[曲线导出](tools/whale_tracks.py)按原动作时间点还原局部旋转，保持四元数方向连续。所有母版只存放在本机。

`review.json` 的 `contacts.v25` 记录挥手、待机关键帧和中点共 218 次测量。袖口与受检手部相交为零，肘、腕截面半径最低分别为原来的 92.8% 和 99.3%。掌心朝前的最小点积为 0.98，指根相对腕部横摆 69 毫米。截面指标只覆盖受检部位，握拳和极限翻掌仍需近看。

### V26 双腿逆向运动学

从 V25 母版运行 `tools/whale_wardrobe.py -- --v26 create`，再分别运行 `probe`、`candidate`。`whale_balance.py` 控制骨盆下沉，按原腿长、外向膝盖和脚踝锚点求解。鞠躬、摇摆、换重心的脚底最大偏移分别降至 0.016、0.029、0.005 毫米。膝角 8.86° 至 25.09°，骨盆投影距鞋底支撑边缘至少 80.31 毫米。骨盆投影只作平衡参考。鞋跟原有约 8 至 9 毫米离地，换重心鞋口最大偏差约 0.75 毫米，仍需实机近看。

### V27 双手表演与重定向

从 V26 母版依次运行 `--v27 create`、`probe`、`candidate`。`whale_acting.retarget` 接收已对齐 T 姿势轴向、裁成闭环的四元数动作，按绑定轴转换局部转动，支持左右镜像。用 V25 右手招呼作为源，手肘和手腕分段跟随。双手招呼 135 个、递手 145 个采样检查手部连续性、循环和抬手位置。固定机位核对了两侧掌心朝向。外部授权动捕尚无源文件，未验证跨骨架实拍数据。

### V28 发束与衣褶回弹

沿用 V27 母版。两端按移动中的骨骼位置分步积分，先计算整条发束，再扣除父级已提供的位移。衣褶滑动时先保留碰撞法向间距。V24.60 对照回放中，30 帧相对 120 帧的普通坐姿发梢偏差从 6.39 降至 0.90 毫米，衣褶从 3.36 降至 2.88 毫米，打断时衣褶从 5.32 降至 1.60 毫米。V27 动作另跑全量回归。此处仍用骨骼弹簧和胶囊碰撞，极端姿态下局部重叠尚未消除。

### V29 近景材质与灯光

使用 V27 母版和 V28 运行时。依次运行 `--v29 create`、`probe`、`candidate`。材质自定义属性控制受光比例、粗糙度和织纹强度。导出时分配底色与自发光，回读检查贴图连接。桌面仅对 `whaleLighting=1` 启用分段明暗、发丝带状高光、冷色轮廓光和布料边缘。正面、斜面近景对照发现初版自发光漏掉顶点颜色，导致眉睫泛白，已修复并重看。沿用现有下巴和刘海描边。

### V30 双端候选与独立试装

V30 沿用 V29 评审母版。桌面保留原网格和分层灯光，头显仅简化长发、两条飘带与接触阴影。沿高度每毫米从 16 个方向锁定发型轮廓，另保留眼前发束。四个方向的静态轮廓抽检最大水平偏差约 0.79 毫米。衣服、配件、身体四张不透明贴图从 4096 降至 2048，保留头部 4096 贴图及原法线图。头显的眉睫、脸和皮肤采用手绘底色，避免自发光盖住顶点颜色。电脑 GLB 为 39,963,752 字节，头显 GLB 为 25,465,156 字节。

在已配置的 Windows 工作区，从根目录运行以下命令。需要本地 V29 候选、Node、Windows PowerShell、Python 3.11 以上、已缓存的桌面与 Android 构建依赖。

```powershell
npm install --prefix build/portraits --no-save --no-package-lock meshoptimizer@1.3.0
node tools/whale_delivery.mjs
node tools/check_portraits.mjs --v30
python tools/whale_trial.py
```

已有指定版本的 meshoptimizer 时跳过安装。生成器在 `build/portraits/v30/` 写入独立的 `headset/whale-portrait.glb`、`desktop/whale-desktop.glb` 和配对摘要。校验骨架、动画、面部和虹膜数据一致，逐顶点核对两个眼骨各绑定 85 个虹膜顶点。稳定版 V19 也使用独立虹膜，保留其手绘材质检查。试装脚本从已跟踪的客户端源码构建，结果位于 `trial/run-*/`。`review.json` 记录包和包内模型的校验值。不得上传试装包。桌面 ZIP 不带语音服务和配置。APK 沿用原应用 ID，手动覆盖安装会替换原应用。

两份 GLB 分别运行 `node tools/check_vrm_motion.mjs <GLB> --dynamics --emphasis --face --turns --gaze --lap --hem --digits --stance --arms --fingers --expression --physics`，保留模型路径、`--dynamics --emphasis` 并将 `--face` 起的参数换为 `--overlays` 再测。再运行 `node tools/check_whale_exit.mjs <GLB>`。两端基础和叠加采样分别为 3,704 与 4,670 个，未触发门限。起身检查通过。

可选头显测试须在已安装对应候选 APK 和调试测试 APK、屏幕唤醒且服务断开的测试设备上单独运行。用 `adb -s $serial shell am instrument -w -e class "$pkg.MotionSmokeTest#whaleCandidate" -e whaleCandidate yes -e requireFrames yes "$pkg.test/androidx.test.runner.AndroidJUnitRunner"`，其中 `$pkg` 为应用 ID。检查 `PortraitPreview` 输出，确认没有跳过。记录加载日志、自动跪坐到挥手再转倾听、主线程回调间隔 P50/P95 和四次 PSS。日志轮询包含读取开销。首帧可见时间、合成器帧时、峰值内存、头眼跟随、触碰、语音同步和连续打断仍需独立实测。

### V30.2 跪坐后摆

从 V29 母版按上文 Blender 流程运行 `--v30.2 create`、`probe`、`candidate`。V30 和 V30.1 没有单独改动 Blender 母版。先在跪坐空间内计算外裙和内衬的下垂量，再将两层约束到原有接触范围并反算回 `SeatedDrape`。第一版压低了鞋跟上方的布并导致起身首帧位移超过 3 毫米，已弃用。当前按坐姿中心留出半径 355 毫米的区域，向外渐增下垂量，保留上裙和前片。双端对比 V30，只有两个裙片的坐姿位置和法线形态数据块变化。

从背面向坐姿中心线水平发射 10,268 条射线，横向覆盖正负 300 毫米，高度 5 至 139 毫米。只统计裙面和内衬，排除鞋、腿、前裙遮挡。第 120 帧未命中数从 2,438 降至 1,208，离地 25 毫米及以上从 1,467 降至 471。这一指标反映指定窗口内的透空，包含自然褶边间隙。另测第 64、92、148、176 帧。鞋与裙面按 481 个半帧采样复测，51 次布料开关对照未增加接触。尾根与上裙在中点仍有 292 对三角形相交。

```powershell
node tools/whale_delivery.mjs --v30.2
node tools/check_portraits.mjs --v30.2
python tools/whale_trial.py --version 30.2
```

产物在 `build/portraits/v30.2/`，沿用 V30 双档预算，旧版和稳定版文件保留。两档各自按 V30 的基础、叠加、起身命令复查。实机对照命令见[开发手册](DEVELOPMENT.md#v19-与-v30-同机对照)。

### V30.3 鞠躬时鲸尾避让

从 V30.2 母版执行 `--v30.3 create`、`probe`、`candidate`。鞠躬沿原关键帧叠加正弦弧，三节尾骨局部俯仰峰值依次为 23°、−8°、−15°，保留首尾姿态。导出和试装步骤沿用 V30.2 命令，将版本参数换为 30.3。头显对照也使用 `-e whaleVersion 30.3` 和 `--v30.3`。

在仓库根目录执行以下离线检查。用 `v30.2` 可测旧档。每份 `tail-contacts.json` 留在对应模型目录。

```powershell
blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v30.3 desktop
blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v30.3 headset
```

按 24 帧每秒采样，鞠躬和跪坐额外测半帧，包含片段末尾。每段开始前归零未写关键帧的骨骼，防止上次跪坐的姿态影响下一段。按静止网格三角形中心高度低于 500 毫米划分下裙。这个量用于定位受影响的裙片，不能解释为穿入深度。分开统计外裙和内衬，并按网格连通性区分尾干与两片尾鳍。

鞠躬的最低接触裙片中心从 353.796 提升至 540.197 毫米，峰值接触三角形对从 787 降至 446。上裙仍有尾根穿出处。44 段动作未测出尾鳍与裙面相交。除跪坐、鞠躬之外的下裙接触只记录待修帧，头发和飘带在此脚本中仅检查鞠躬。实际物理叠加与动作切换需另测。

<a id="whale-full-geometry"></a>
### V30.31 头显保留母版几何

使用 V30.3 已导出的 `whale-v30.3.glb`，无需另建 Blender 工程。以下命令在仓库根目录执行。输出单独保存在 `build/portraits/v30.31/`，不覆盖 V30.3 或稳定模型。

```powershell
node tools/whale_delivery.mjs --v30.31
node tools/check_portraits.mjs --v30.31
blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v30.31 desktop
blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v30.31 headset
python tools/whale_trial.py --version 30.31
```

大肥鱼的头显和电脑导出都取消三角形总数限制。完整几何模式保留原始顶点和索引，校验所有网格属性、形态、骨架和动画数据在双端一致。仍检查索引类型、越界、缓冲区和三角形完整性。V30、V30.2、V30.3 按原命令复现旧减面，便于同机对照。

两端均为 134,399 个三角形。头显相较 V30.3 保留了 13,368 个头发、648 个飘带和 482 个接触阴影三角形，仍沿用头显材质和贴图处理。未改脸部或动作。按 V30 的基础、叠加和起身命令复测，设备测试指定 `-e whaleVersion 30.31`，比较时加 `--v30.31`。查看[完整计划](docs/WHALE_PLAN.md#device)后再决定是否需要局部减面。

<a id="whale-accents"></a>
### V30.4 欢呼、跳舞和跳跃

由 V30.3 母版执行 `tools/whale_wardrobe.py -- --v30.4 create`、`probe`、`candidate`，再按 V30.31 的双端流程将版本号换为 `30.4`。在动作后半段抬起第一节尾骨，第二、三节分别补偿 40% 和 60%。欢呼、跳舞、跳跃峰值依次为 10°、11°、9°。首尾还原，双端各只有九条尾骨旋转数据发生变化。

全动作检查仍按原始采样写入 `tail-contacts.json`。V30.31 和 V30.4 另生成 `tail-accents.json`，逐半帧检查三段动作的外裙、内衬、头发和四件飘带。下裙命中依次从 22/64、54/148、25/73 降到零。左侧飘带原有 100 个命中采样，剩 95 个，未增加其他位置接触。第五节尾骨在三个动作中每半帧最大移动量分别为 38.414、23.022、31.657 毫米，与 V30.31 持平。跳舞最大相邻转角从 2.390° 变为 2.404°。未覆盖设备实时混合与渲染。

V31 试形独立执行 Blender `-P tools/whale_face_study.py -- create` 和 `-- export`，源为 V30.3。A 只调整下颌，中央上提 1.5 毫米，保留 48 个唇缝顶点。B 只调整领口与领饰，最大向下 5 毫米、向前 2.5 毫米。输出 `build/portraits/v31-study/`，两版分别检查静态、23 个形态键与 99 个说话叠加眨眼样本。均未合入 V30.4。

<a id="whale-greeting"></a>
### V30.41 侧身问候、虹膜和牙齿

按 [ZipZipPipe 鲸鱼女仆原画收录页](https://xn--pssy23gqgbz2d718b.com/works/deepseek202610170005.html)评审。两版都用桌面渲染器、840 × 840 正交画面、`tailGreeting` 第 31 帧（24 帧/秒）、角色偏航 0.24 弧度，不叠加随机注视和说话。近景量取时缩放 3.36，镜头高度 0.60。双眼中心取虹膜 UV 中心最近顶点的投影，原画按可见虹膜估读。过笑口中央垂直于双眼连线量取开口，计入上齿。以下为二维近似值，受画风和透视影响。

| 观察项 | 原画 | V30.4 | V30.41 |
|---|---:|---:|---:|
| 两眼中心连线倾角 | 约 17° | 13.7° | 15.9° |
| 笑口高度 / 双眼间距 | 约 27% | 约 23% | 约 26% |

此次采用[问候修正](tools/whale_greeting.py)。头部在原有动作基础上回转，减轻上睑遮盖，虹膜加深上沿、分开瞳孔和下方反光。保留独立眼骨。招呼首尾回到原姿势。调整金边菱形领针和三颗前襟扣，沿用袖口、手指和裙摆。试稿 A 会继续缩短眼下到颏尖的距离，B 会扩大原画中较窄的颈部空隙，均留作备选。

从 V30.4 母版生成新副本。已有 V30.41 工程时跳过 `create`。其余双端动作、起身、尾裙检查按 V30.31 的流程换用版本号 `30.41`。

```powershell
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v30.41 create
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v30.41 probe
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v30.41 candidate
node tools/whale_delivery.mjs --v30.41
blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_smile.py -- build/portraits/v30.41/desktop/whale-desktop.glb build/portraits/v30.41/headset/whale-portrait.glb
python tools/whale_trial.py --version 30.41
```

新候选回读后自动检查下排牙齿与下巴前侧三角面。单独运行[复查脚本](tools/check_whale_smile.py)也能比较旧版。两端各自的问候从 4 / 32 个关键帧相交降至 0，讲话保持 0 / 33。另组合 4 档张口、11 档微笑和 11 档眨眼，从 209 / 484 降至 0。组合为压力测试，不能用来估计日常发生率。此检查只覆盖下齿与下巴，不覆盖全部口腔或设备实时混合。

本机评审目录中的 `compare.png`、`full.png`、`turnaround.png`、`expressions.png` 和 `tiers.png` 分别记录近景、全身、五向、表情和双端资产。最后一张由同一桌面渲染器生成。交互预览为 `whale-v30.41.html`。图片和预览单独保存，以上导出命令不会生成它们。

<a id="whale-daily"></a>
### V30.5 日常动作与长发分层

从 V30.41 本机工程制作。已有 V30.5 母版时跳过 `create`。Blender 进程需要能调用 Node.js 来生成长发贴图。双端运动与起身复测沿用 V30.31 的步骤，版本号改为 `30.5`。

```powershell
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v30.5 create
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v30.5 probe
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v30.5 candidate
node tools/whale_delivery.mjs --v30.5
node tools/check_portraits.mjs --v30.5
python tools/whale_trial.py --version 30.5
```

[日常动作](tools/whale_daily.py)按每段四分之三处的尾根俯仰计算补偿。动作进行到 37% 开始抬起，66% 达到目标，82% 后回落。中段两节分担反向转角。两端与 V30.41 逐块核对，动作只改 37 × 3 条尾骨旋转轨道。骨盆、后裙、手臂、脚底和其他动作保留原值。

[长发](tools/whale_locks.py)按表面边缘距离分配细边、反光和暗部，分束错开水蓝色起点。测距时合并 UV 接缝的重合点，原网格保持不变。[颜色贴图](tools/whale_lock_paint.mjs)沿用 768 × 768 尺寸，写入前限制最亮处的颜色值。导出差异限于长发 UV、顶点色和一张 PNG。两端各 134,399 个三角形、19 个材质和 48 段动画。发梢的宽片轮廓仍待调整。

以下回归需要 V30.41 和 V30.5 两版的双端导出物。第一次比较先为旧版生成 `tail-daily.json`。已有同一份模型的记录时，可跳过旧版采样。

```powershell
foreach ($target in 'desktop','headset') {
    $file = if ($target -eq 'desktop') { 'whale-desktop.glb' } else { 'whale-portrait.glb' }
    $parent = "build/portraits/v30.41/$target/$file"
    $model = "build/portraits/v30.5/$target/$file"
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v30.41 $target
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v30.5 $target
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_transitions.py -- $model
    node tools/check_whale_swing.mjs $parent $model
}
```

| 单端检查 | V30.41 | V30.5 |
|---|---|---|
| 44 段原采样，鲸尾与下裙 | 496 / 3,161 | 0 / 3,161 |
| 37 段加密到半帧并包含片尾，鲸尾与下裙 | 999 / 4,469 | 0 / 4,469 |
| 同一组加密采样，鲸尾与左飘带 | 707 / 4,469 | 683 / 4,469，无新增命中时间点 |
| 四组动作切换，鲸尾与下裙 | 桌面基线 21 / 160 | 两端各 0 / 160 |
| 待机、挥手的尾尖骨横向行程 | 266.3、396.0 毫米 | 270.2、403.1 毫米 |

[切换检查](tools/check_whale_transitions.py)按桌面端 180 毫秒过渡，在前段进度 65%、75%、85%、96% 分别开始，每次取 10 个姿态。检查待机到挥手、挥手到倾听、说话到思考及思考到说话，结果保存在 `tail-transitions.json`。37 段首尾的尾尖骨位置差均低于 0.01 毫米。[轨迹复测](tools/check_whale_swing.mjs)在 Three.js 中按每秒 48 次采样，把横向行程、路径长度和相邻点最大位移与转角写入 `tail-swing.json`。原采样和加密采样有重叠，不能相加。上裙出口和左飘带单列，动作混合未包含设备实时物理和手部交互。

本机另存 `compare.png`、`rear.png`、`full.png`、`tiers.png` 与 `review.png`。双端模型均用桌面渲染器出图。`reference.png` 以相近的画面高度并排展示 ZipZipPipe 原画与问候动作，两者姿势有差别。`motion.html` 可同步查看两版的动作和转场，`whale-v30.5.html` 可近看和旋转本版。以上命令不生成评审页和截图。

<a id="whale-kneeling"></a>
### V30.6 跪坐支撑与中途起身

从本机 V30.5 母版另存。已有 V30.6 工程时跳过 `create`。沿用 V30.5 所需的 Blender、Node.js 和本地素材。回放检查沿用 V30.31 的 Three.js 环境。稳定版文件和本机试装包分开保存。

```powershell
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v30.6 create
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v30.6 probe
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v30.6 candidate
node tools/whale_delivery.mjs --v30.6
node tools/check_portraits.mjs --v30.6
foreach ($target in 'desktop','headset') {
    $file = if ($target -eq 'desktop') { 'whale-desktop.glb' } else { 'whale-portrait.glb' }
    $parent = "build/portraits/v30.5/$target/$file"
    $model = "build/portraits/v30.6/$target/$file"
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_seated.py -- $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v30.6 $target
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_transitions.py -- $model
    node tools/check_whale_swing.mjs $parent $model
    node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --lap --hem --digits --stance --arms --fingers --expression --physics
    node tools/check_vrm_motion.mjs $model --lap --hem --digits
    node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
    node tools/check_whale_exit.mjs $model
}
node tools/check_whale_exit.mjs build/portraits/whale-desktop.glb
node tools/check_whale_exit.mjs app/src/main/assets/whale-portrait.glb
python tools/whale_trial.py --version 30.6
```

[跪坐修形](tools/whale_kneeling.py)在坐姿空间调整外裙、里布及花边，保留鞋跟空间。膝前分成两处支撑，中央向内收。第 52–64 帧让布料略早落下，起身按相反顺序展开。[过渡检查](tools/whale_seat_contacts.py)按半帧检测布层相交，把必要的位移还原到同一个形态键。最终稿经 6 轮修正，最大调整 0.285 毫米。按鞋与裙边的最低位置修正骨盆高度，站姿与坐稳高度保持不变。

两端各保留 134,399 个三角形、19 个材质、48 段动画和 23 个面部形态键。各自与 V30.5 对照，5,220 个二进制数据段中有 6 段变化，分别是外裙和里布的 `SeatedDrape` 位移与法线，以及 `sitSeiza` 的裙摆权重和骨盆平移。头部和其他动画数据不变。

**双端复查。** [回读工具](tools/check_whale_seated.py)在每个 GLB 旁生成 `seated-review.json`。两份报告内容一致。射线位置、方向和前版相同，透空数仅代表该组射线未命中。各部位对照数值见[精修方案](docs/WHALE_PLAN.md#seated)。

- 481 个起坐姿态未检出鞋裙相交、外裙或里布主片自交、鲸尾穿入下裙。51 个布料形变开关对照姿态未新增相交三角形对。计入原有装饰与布层搭接，中点关闭形变时有 4,289 对，开启后有 4,199 对。
- 坐下和起身阶段每四分之一帧检查一次，514 个采样的最大离地间隙为 5.42 毫米。Three.js 半帧检查开启和关闭模拟时分别为 5.02 和 4.25 毫米。另测待机混入坐姿的四帧过渡，第 −2 帧最低点低于地面 0.797 毫米，与 V30.5 一致，仍在原 1 毫米容差内。
- 起身打断在距站姿 1.42–1.95 秒的区段降到 6 倍速，位移较小的区段加快。最长轨迹耗时约 345.2 毫秒，实际显示还受调度影响。用同一 V30.6 候选对照旧节奏，30 帧/秒时裙摆的最大单帧位移由 201.21 降至 172.82 毫米，72 帧/秒时由 84.21 降至 73.19 毫米。V19 和 V30.6 均通过首帧检查与全程峰值检查。

**尚未消除的接触。** 以正后方为 0°，另取左右 30° 和 60° 的水平视线，检查相交线段中点到视点之间有无遮挡。三角形均按不透明处理。每个中点只计一次，最终观感仍需看着色、透明度和双眼画面。

| 位置 | 抽查结果 | 复核重点 |
|---|---|---|
| 尾根出口 | 跪坐第 120 帧有 143 对外裙、149 对内衬搭接。84 个中点在至少一侧可见，全部属于外裙 | 低头和转身时接缝有无断开、内衬外露 |
| 左飘带与尾巴 | 挥手第 4 帧有 20 对相交，其中 10 个中点可见。说话第 3 帧为 7 / 16 | 近看摆动时有无穿出或闪烁 |
| 长发与泡袖 | 跪坐第 92 帧左袖 10 / 54、第 148 帧右袖 10 / 17 个交线中点可见 | V31 调肩颈和发束时复查，V32 收肘后重测 |

本机 `build/portraits/v30.6/` 另存 `weight.png`、`views.png`、`rear.png`、`tiers.png` 与 `motion.html`。回放页用两版电脑 GLB 和各自的起身速度，可旋转、慢放、定位离地最大帧并模拟第 2.5 秒打断。截图与回放未开启实时布料，头显模型对照图也由电脑渲染。上述命令不生成截图或回放页。独立试装包未安装。

<a id="whale-silhouette"></a>
### V31 脸、颈肩、长发与围裙

从 V30.6 母版另存，沿用该版的 Blender、Node.js 和本机素材。已有 V31 工程时跳过 `create`。保留 V30.6 两端 GLB 作基线。母版、本机试装包和所有评审图仅留在本机。

```powershell
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v31 create
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v31 probe
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v31 candidate
node tools/whale_delivery.mjs --v31
node tools/check_portraits.mjs --v31
blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_silhouette.py -- build/portraits/v30.6/desktop/whale-desktop.glb --dense
foreach ($target in 'desktop','headset') {
    $file = if ($target -eq 'desktop') { 'whale-desktop.glb' } else { 'whale-portrait.glb' }
    $parent = "build/portraits/v30.6/$target/$file"
    $model = "build/portraits/v31/$target/$file"
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_silhouette.py -- $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_silhouette.py -- $model --dense
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_smile.py -- $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_seated.py -- $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v31 $target
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_transitions.py -- $model
    node tools/check_whale_swing.mjs $parent $model
    node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --lap --hem --digits --stance --arms --fingers --expression --physics
    node tools/check_vrm_motion.mjs $model --lap --hem --digits
    node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
    node tools/check_whale_exit.mjs $model
}
python tools/whale_trial.py --version 31
```

[造型修正](tools/whale_silhouette.py)为脸和描边、长发、领口与领结、站姿围裙增加可调形态键。在副本中将相应键静音或调至 0 可回看原形，领口与领结要一起调整 `Bodice and sleeves`、`Cuff trim` 两个对象。虹膜颜色由画布控制。导出时合并静态修正，保留原 23 个脸部形态。脸部修改 423 个顶点，描边修改 422 个顶点，最大位移分别为 2.559 和 2.621 毫米。静音复测时两组位移为零，48 个唇缝点保持原位。

**围裙的站姿和坐姿。** 母版的 `V31 Standing apron` 表示缩短量。导出的外裙在站姿已缩短，`ApronEase` 表示恢复的长度，里布对应位移为零。第 10–44 帧恢复全长，第 52–64 帧使用原 `SeatedDrape` 支撑膝前和后摆。起身时顺序反转。试衣检查共用这两条曲线。[轨道检查](tools/whale_seated_tracks.mjs)按每帧的目标数读取权重，兼容原单轨模型，检查顺序、对称、范围及两轨之间的插值区间。

| 复测范围 | V31 双端各自结果 |
|---|---|
| 表情和视线 | 23 个形态及 99 组说话眨眼通过，900 个睁眼检查未见虹膜或眼白漏边。问候 32、说话 33、组合 484 个样本未见下齿穿出 |
| [发束与泡袖](tools/check_whale_silhouette.py) | 快速检查输出 `silhouette-review.json`。加 `--dense` 使用与鲸尾检查相同的帧，输出 `silhouette-dense.json`。相交从 3,041 / 3,161 降到 198 / 3,161。跪坐 481 个姿态无相交。[8 段动作仍需处理](docs/WHALE_PLAN.md#design) |
| 围裙与主裙 | 静止网格中，围裙下缘从离地 575.55 毫米改到 638.55 毫米。起坐两端每半帧和同姿势的全长围裙比较，共 178 个采样，未新增跨层相交。围裙内部新增 257 对三角面接触，包含花边搭接，需近看 |
| 跪坐和打断 | 481 个姿态未见鞋与裙面相交，后摆透空 745 / 10,268、围裙侧缘 0 / 2,112。30、72 帧/秒分别在 6 处打断，裙摆与围裙均回到站姿 |
| 回归 | 开关实时布料各 3,704 个样本，动作叠加 4,670 个样本。鲸尾下裙检查 3,161 个样本和 160 个切换样本通过。尾根搭接和挥手第 4 帧左飘带仍需复核 |

本机 `build/portraits/v31/` 另存原画与两版对照 `reference.png`、`reference-face.png`，多角度 `angles.png`、`standing.png`，表情 `expressions.png`，发袖与飘带 `sleeves.png`，双端模型 `pairs.png`。打开 `review.html` 可同步旋转、缩放、逐帧及慢放两版桌面模型。`V31-silhouette.mp4` 为 18 秒问候、转面和起坐回放。以上评审素材单独制作，未启用实时布料。头显模型对照图由电脑渲染。尚未佩戴验证实际画质、双轨播放和开销。

<a id="whale-reach"></a>
### V31.1 抬手和侧发

沿用 [V31](#whale-silhouette) 的本机环境，保留 V31 母版和两端导出件。已有 `art-local/whale/v31.1/whale-v31.1.blend` 时跳过 `create`。[制作脚本](tools/whale_reach.py)按动作分别调整锁骨、上臂和发根。侧发形态键 `V31.1 Side curls and nape` 可单独关闭。两侧腋下 68 个顶点和弯肘处 675 个顶点各有独立标记，沿用已有骨骼和 UV。

```powershell
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v31.1 create
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v31.1 probe
blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- --v31.1 candidate
node tools/whale_delivery.mjs --v31.1
node tools/check_portraits.mjs --v31.1
foreach ($target in 'desktop','headset') {
    $file = if ($target -eq 'desktop') { 'whale-desktop.glb' } else { 'whale-portrait.glb' }
    $parent = "build/portraits/v31/$target/$file"
    $model = "build/portraits/v31.1/$target/$file"
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_silhouette.py -- $model --dense
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_silhouette.py -- $model --half-steps
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_smile.py -- $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_seated.py -- $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v31.1 $target
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_transitions.py -- $model
    node tools/check_whale_swing.mjs $parent $model
    node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --lap --hem --digits --stance --arms --fingers --expression --physics
    node tools/check_vrm_motion.mjs $model --lap --hem --digits
    node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
    node tools/check_whale_exit.mjs $model
}
python tools/whale_trial.py --version 31.1
```

**离线结果。** 两个 GLB 各保留 134,399 个三角形和 48 段动画。检查 V31 与 V31.1 桌面导出的轨道数据，9 段共修改 18 条旋转曲线，另增 20 条发根旋转曲线，其余 39 段的时间和输出数据相同。新轨道沿用头骨时钟，起止回到绑定姿势，发梢继续使用原有惯性。两端几何和动画一致。

| 检查 | 两端各自结果 |
|---|---|
| 发袖 | `--dense` 保留旧采样，198 / 3,161 降至 0。`--half-steps` 将 44 段动作都细分到半帧并包含末端，0 / 5,676，输出 `silhouette-half.json`。两者有重合 |
| 肩肘 | 肩部最长拉伸 6.16 倍，肘部 2.14 倍，双肘最小半径比 0.868。原限值依次为小于 6.5、小于 2.2、至少 0.85 |
| 表情和头发 | 23 个脸部形态、99 个说话眨眼组合和 900 个睁眼检查通过。6,588 个虹膜探测点未发现头发遮挡。32 个问候、33 个说话和 484 个叠加采样未发现下齿穿出 |
| 布料和鲸尾 | 开关惯性各 3,704 个基础采样，鲸尾和下裙 3,161 个采样、4 段切换共 160 个采样通过。30 和 72 帧/秒各测 6 处起身打断。围裙 178 个采样未新增跨层相交，花边搭接和尾根问题保留 |

**以下两组在 V31.1 当时的控制器下失败。** [连续追视与强制叠加](docs/WHALE_PLAN.md#reach)分别运行，保留非零退出码。`--follow` 让桌面控制器按连续移动的目标驱动胸廓和头部，每段从居中开始。它不代表 PICO 运行时。`--overlays` 保留原有手臂、裙摆等组合检查。加 `--sleeves` 还会检查泡袖和头发，能用于 V31 基线。V31.1 的基础动作已默认检查发袖。

```powershell
node tools/check_vrm_motion.mjs build/portraits/v31.1/desktop/whale-desktop.glb --follow --dynamics --emphasis
node tools/check_vrm_motion.mjs build/portraits/v31.1/desktop/whale-desktop.glb --overlays --sleeves --dynamics --emphasis
node tools/check_vrm_motion.mjs build/portraits/v31.1/headset/whale-portrait.glb --overlays --sleeves --dynamics --emphasis
```

本机 `build/portraits/v31.1/` 保存 `compare.png`、`actions.png`、`face.png` 和 `clients.png`。打开 `review.html` 默认定位伸懒腰第 37 帧，可拖动旋转、慢放、逐帧和定位 11 处动作。`V31.1-reach.mp4` 和 `V31.1-full.mp4` 各 18 秒、24 帧/秒，欢呼使用半速。评审图和视频使用电脑回放，未开启实时布料和指针追踪。试装包在 `trial/run-*/`，用同目录的 `review.json` 核对包内模型。均留在本机。

<a id="whale-v56"></a>
### V56 · 赤脚素体与穿鞋参照

按[重建与验收步骤](docs/WHALE_BODY56.md)从 V55 另存。打开后默认显示赤脚第 16 帧。选择骨架并切换到 `V56 Kneel`，将播放范围设为 0 到 240 帧，可检查下跪、保持与起身。需要穿鞋参照时，隐藏赤脚网格并显示 `V56 Shoe fitting body`，选择原动作。新旧脚掌的顶点顺序不同，禁止按顶点序号直接转移鞋袜权重。

<a id="whale-v55"></a>
### V55 · 提裙、落脚与跪坐后摆

[测量、复查和未决项](docs/WHALE_GREETING55.md)。从 V54 母版另存 V55。使用下方 V52 至 V53 的命令，把循环改成 `foreach ($v in 55)`。缺少 V54 时从已有的上一版继续，V50 之后的母版依次是 52、53、54、55。

在 [问候脚本](tools/whale_greeting55.py)调整肘部方向、后脚位移、脚尖朝向和 `GreetingFold`。手臂、表情与裙摆共享问候时间轴。用 [坐姿脚本](tools/whale_hem55.py)调整 `SeatedDrape` 的侧后扇区。两种形态单独复查，保留 V54 的头身与小腿。重复制作时先归档原母版。改变网格顺序、绑定或形态后须重新校准[花边修正量](tools/whale_trim55.py)，并对最终两份模型重新采样。

<a id="whale-v54"></a>
### V54 · 全身比例和站姿

[比例记录和复验](docs/WHALE_PROPORTIONS54.md)包含原画量法、手臂惯性和尾部复测。使用同一份 V53 母版创建 V54，在 Blender 的形态键中查看 `V54 Crown to chin`、`V54 Crown and back locks` 和 `V54 Lower leg contour`。头部与虹膜配套，统一倍率由[制作脚本](tools/whale_proportions54.py)定义。复核五官时使用导出后的文件，脚本会将最终的口型位移与追视轨道换到新比例。待机、倾听和说话的重心与侧裙曲线在[站姿脚本](tools/whale_standing54.py)里调整。

有 V53 母版时，将下方循环改成 `foreach ($v in 54)`。没有 V53 时，从 V50 顺序执行 `foreach ($v in 52,53,54)`。复查脚本 `check_whale_52.py` 继续使用实际版本参数。Blender 读取头显版时用还原后的 `review-standard.glb`，Node 动作检查与预览播放器直接读取 `whale-portrait.glb`，避免重复恢复动画。

<a id="whale-v53"></a>
### V52 至 V53 · 握持和裙摆

**V53 基线**　[测量与局限](docs/WHALE_52_53.md)。V51 只调整头显交付，所以 Blender 母版从 V50 到 V52 再到 V53。保留十个右臂和手指关节的旋转曲线、独立的握持标记、问候与坐姿各自的形态键。源工程与试装包留在本机，稳定模型保持 V19。

使用 Blender 5.3、Node.js 与已有 V50 母版按顺序执行。改动造型步骤前将旧母版另存，避免覆盖手工调整。头显的标准通道复查副本只供离线检查。

```powershell
foreach ($v in 52,53) {
    $dir = "build/portraits/v$v"
    if (!(Test-Path "art-local/whale/v$v/whale-v$v.blend")) {
        blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- "--v$v" create
        if ($LASTEXITCODE) { throw "create V$v" }
    }
    foreach ($op in "probe","candidate") {
        blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- "--v$v" $op
        if ($LASTEXITCODE) { throw "$op V$v" }
    }
    node tools/whale_delivery.mjs "--v$v"
    if ($LASTEXITCODE) { throw "delivery V$v" }
    $h = "$dir/headset"
    node --input-type=module -e "import {readFileSync,writeFileSync} from 'node:fs'; import {reviewGlb} from './tools/whale_pico_channels.mjs';writeFileSync('$h/review-standard.glb',reviewGlb(readFileSync('$h/whale-portrait.glb')))"
    if ($LASTEXITCODE) { throw "restore V$v" }
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_52.py -- "--v$v" "$h/review-standard.glb" "$dir/desktop/whale-desktop.glb"
    if ($LASTEXITCODE) { throw "verify V$v" }
    foreach ($target in "headset","desktop") {
        $d = "$dir/$target"
        $model = if ($target -eq "headset") { "$d/whale-portrait.glb" } else { "$d/whale-desktop.glb" }
        node tools/check_vrm_motion.mjs $model --overlays --sleeves --dynamics --emphasis --grip
        if ($LASTEXITCODE) { throw "grip $target V$v" }
        node tools/check_whale_step.mjs $model
        if ($LASTEXITCODE) { throw "step $target V$v" }
        $review = if ($target -eq "headset") { "$h/review-standard.glb" } else { $model }
        blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_seated.py -- $review
        if ($LASTEXITCODE) { throw "seat $target V$v" }
        node tools/check_whale_interruptions.mjs $model --json --html "$d/interruptions.html" > "$d/interruptions.json"
        if ($LASTEXITCODE) { throw "interruptions $target V$v" }
        blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- "v$v" $target
        if ($LASTEXITCODE) { throw "tail $target V$v" }
    }
}
```

基础、连续追视、无附加物理三组继续沿用下方 V40 的检查。可将 `$env:WHALE_DESKTOP_GLB` 指向本机 `desktop/whale-desktop.glb`，再运行 `node --test 'desktop/*.test.mjs'`。制作候选试装包见[同机验收](docs/WHALE_ACCEPTANCE.md)。头显动作测试沿用 [V51 步骤](docs/WHALE_PICO51.md)，将 `-e whaleVersion` 设置为实际安装的候选。

<a id="whale-v51"></a>
### V51 · 头显播放

**历史候选**　复用下方 V50 母版和原始 GLB。头显独立播放形态和接地阴影，桌面保留标准动画。对照导出命令、Blender 离线回读方式与真机测量见 [V51 播放记录](docs/WHALE_PICO51.md)。导入 Blender 前需恢复头显文件中独立保存的动画通道。后续修改造型时从 V50 母版另存，保持当前双端交付方式。

<a id="whale-v50"></a>
### V46 至 V50 · 侧发、口型和提裙问候

**造型基线**　从 [V45](#whale-v45) 继续制作。V46 调整双端起身节奏，直接使用 V45 的几何。V47 至 V50 逐版另存母版，保留 V19 的稳定文件。历史模型和本地素材的准备方式见 [ASSETS.md](ASSETS.md)。每版的对照结果、剩余缺陷和检查范围见 [V46 至 V50](docs/WHALE_46_50.md)。

在仓库根目录用 Blender 5.3.1、Node.js 和已有的 V45 母版、原始候选执行。只在母版缺失时运行 `create`。改动已存在的造型工序时先把试稿另存，再从对应父版重新生成。

```powershell
node tools/whale_delivery.mjs --v46
if ($LASTEXITCODE) { throw "delivery V46" }
foreach ($v in 47..50) {
    if (!(Test-Path "art-local/whale/v$v/whale-v$v.blend")) {
        blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- "--v$v" create
        if ($LASTEXITCODE) { throw "create V$v" }
    }
    foreach ($op in 'probe','candidate') {
        blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- "--v$v" $op
        if ($LASTEXITCODE) { throw "$op V$v" }
    }
    node tools/whale_delivery.mjs "--v$v"
    if ($LASTEXITCODE) { throw "delivery V$v" }
    node tools/check_portraits.mjs "--v$v"
    if ($LASTEXITCODE) { throw "profile V$v" }
}
$base = "build/portraits/v50"
blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_50.py -- "$base/desktop/whale-desktop.glb" "$base/headset/whale-portrait.glb"
if ($LASTEXITCODE) { throw "V50 geometry" }
node --test tools/whale_seated_tracks.test.mjs tools/whale_acceptance.test.mjs
if ($LASTEXITCODE) { throw "V50 tracks or acceptance" }
```

`$base/review.json` 中的 `contacts.v41` 记录问候时指尖与布面的距离，`contacts.v48` 记录跪坐后摆，`contacts.v50.greeting` 记录逐层抬升与布料新增交叠，`contacts.v50.emotion` 记录五种情绪与五个元音的组合。问候和跪坐共用裙子节点。修改时保持形态顺序为 `SeatedDrape`、`ApronEase`、`GreetingFold`，两段动作只驱动各自的形态。

接着复用下方 V40 的 `foreach ($target ...)` 复测，将 `$dir` 指向 `build/portraits/v50/$target`，鲸尾检查的版本参数改为 `v50`，对照输入使用 `build/portraits/v45/$target/$file`。按[同机验收手册](docs/WHALE_ACCEPTANCE.md)生成 V19 与 V50 配对包，两个版本的安装包和所有回放只留在本机。

<a id="whale-v45"></a>
### V41 至 V45 · 手指、服装、身材与表情

**历史候选**　V45 可从 [V40 母版](#whale-v40) 连续制作。每个阶段读取上版母版并另存，导出则以同一原始主源重放全部工序。保持肩腕节奏、眼球绑定、23 个表情、48 段动作及双端完整几何。见[分版结果与局限](docs/WHALE_41_45.md)。

| 阶段 | 制作工序 | 核对 `build/portraits/v45/review.json` |
|---|---|---|
| V41 | [问候手指](tools/whale_pinch41.py) | `contacts.v41` 的指尖距离、拇指距离和采样数 |
| V42 | [围裙与花边](docs/WHALE_APRON42.md) | `contacts.v42` 的内部与跨层新增相交 |
| V43 | [鲸尾出口](docs/WHALE_FLUKE43.md) | `contacts.v43` 五个坐姿的闭环宽度、长度和可见交线 |
| V44 | [肩颈和小腿](docs/WHALE_SHAPE44.md) | `contacts.v44` 的肩高与着装截面 |
| V45 | [面部精修](docs/WHALE_PORTRAIT45.md) | `contacts.v45.lipPairs` 记录唇片自交，`contacts.v39.mouth` 记录嘴唇、下半脸与口腔内件相交 |

```powershell
foreach ($v in 41..45) {
    if (!(Test-Path "art-local/whale/v$v/whale-v$v.blend")) {
        blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- "--v$v" create
        if ($LASTEXITCODE) { throw "create V$v" }
    }
    foreach ($op in 'probe','candidate') {
        blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- "--v$v" $op
        if ($LASTEXITCODE) { throw "$op V$v" }
    }
    node tools/whale_delivery.mjs "--v$v"
    if ($LASTEXITCODE) { throw "delivery V$v" }
}
```

用[交付文件复查脚本](docs/WHALE_41_45.md#复测两份交付文件)核对 V41 至 V45 的变化，接着复用下方 V40 的 `foreach ($target ...)` 检查。把 `$dir` 指向 `build/portraits/v45/$target`，鲸尾检查的版本参数改为 `v45`。口型和日常摆尾的上一版输入都使用 `build/portraits/v40/$target/$file`。双端分别执行，保留同版本的姿态、追视与强制转头日志。制作同机对照包使用 `python tools/whale_trial.py --version 45 --pair`，接着按[验收手册](docs/WHALE_ACCEPTANCE.md)确认身份。V35、V40 和 V45 各自保留独立的验收目录。

<a id="whale-v40"></a>
### V36 至 V40 · 大肥鱼问候与坐姿

**上轮对照**　[V40 离线候选](docs/WHALE_36_40.md)沿用 48 段动作、23 个表情和每档 134,399 个三角形。问候时左脚支撑、右脚斜收，肩部、手腕与裙摆错开起落。回放原画与 V35 时，比较头部倾斜、下巴弧线、手腕与裙边、鞋跟和裙摆的高度差。手指尚未捏住裙褶。稳定大肥鱼为 V19，默认角色为奶蛙。

**复现**　先按 [V35](#whale-v35) 准备 V34 母版、V35 双端文件与摆尾记录。V36 只改起身时钟，复用 V34。V37 从 V34 开始，之后各版依次从上一份 Blender 母版创建。使用本机 Blender 5.3，在项目根目录执行，已有母版时跳过创建以保留手工调整。

```powershell
foreach ($v in '36','37','38','39','40') {
    if ($v -ne '36') {
        if (!(Test-Path "art-local/whale/v$v/whale-v$v.blend")) {
            blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- "--v$v" create
            if ($LASTEXITCODE) { throw "create V$v" }
        }
        foreach ($op in 'probe','candidate') {
            blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- "--v$v" $op
            if ($LASTEXITCODE) { throw "$op V$v" }
        }
    }
    node tools/whale_delivery.mjs "--v$v"
    if ($LASTEXITCODE) { throw "delivery V$v" }
}
foreach ($target in 'desktop','headset') {
    $file = if ($target -eq 'desktop') { 'whale-desktop.glb' } else { 'whale-portrait.glb' }
    $dir = "build/portraits/v40/$target"
    $model = "$dir/$file"
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_face39.py -- "build/portraits/v38/$target/$file" $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_silhouette.py -- $model --half-steps
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_smile.py -- $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_seated.py -- $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v40 $target
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_transitions.py -- $model
    node tools/check_whale_swing.mjs "build/portraits/v35/$target/$file" $model
    node tools/check_whale_step.mjs $model
    node tools/check_vrm_motion.mjs $model --dynamics --emphasis --face --turns --gaze --lap --hem --digits --stance --arms --fingers --expression --physics
    node tools/check_vrm_motion.mjs $model --follow --dynamics --emphasis
    node tools/check_vrm_motion.mjs $model --overlays --dynamics --emphasis
    node tools/check_vrm_motion.mjs $model --lap --hem --digits
    node tools/check_whale_exit.mjs $model
    node tools/check_whale_interruptions.mjs $model --json --html "$dir/interruptions.html" > "$dir/interruptions.json"
    node tools/check_whale_finish34.mjs $model
}
```

自 V37 起，强制叠加默认检查发袖。给旧模型复测同一条件时须额外传入 `--sleeves`。V40 姿态与 V33 不同，材质检查只做单档分层观察。打包使用 `python tools/whale_trial.py --version 40 --pair`，安装前先按[同机三轮](docs/WHALE_ACCEPTANCE.md)核对身份，保留 V19 回退包。模型、母版、参考图和回放均留在本机。

<a id="whale-v35"></a>
### V31.2 至 V35 · 两端候选与验收

**交付状态**　应用 6.1.0（36）仍用大肥鱼 V19，默认角色是奶蛙。V35 供本机评审，模型、参考图、回放、安装包和测试日志按[本地资源说明](ASSETS.md)保管。没有头显性能与佩戴结论。

| 版本 | 制作步骤 | 保留与变化 |
|---|---|---|
| V31.2 | [肩部发束](tools/whale_clearance.py) | 从 V31.1 另存母版。在 `Hair` 的前两个造型键之上加 `V31.2 Turn clearance`，17,414 个顶点受影响，最大位移 30.282 毫米。回读时合并进静态基形，保留原有骨骼及发梢惯性 |
| V32 | [动作曲线](tools/whale_gestures.py) | 从 V31.2 另存。待机、倾听、挥手、打招呼、鲸尾问候、思考、递手、欢呼、伸懒腰、跪坐共 10 段。沿用原采样时刻与腿部动作，坐姿绕肩腕连线收肘，手腕反向补偿 |
| V33 | [行为](docs/WHALE_PRESENCE.md)与[连续动作](docs/WHALE_INTERRUPTS.md) | 复用 V32 主源。身体保留动作自身的转动，视线输入只驱动头眼。挥手转倾听的交叉淡入持续 300 毫秒 |
| V34 | [材质与着色](docs/WHALE_FINISH.md) | 从 V32 另存。改 6 个材质，保护其余材质和贴图。头显保留完整几何。镜面扩展为可选 |
| V35 | [同机对照](docs/WHALE_ACCEPTANCE.md) | 复用 V34 主源。校准两端起身速度，提前缓冲，保留同一模型双档及对照包 |

**复现。** 按 [V31.1](#whale-reach) 准备本机依赖与母版。V33、V35 是交付版，分别由 V32、V34 主源导出，不创建多余的 Blender 工程。母版已有时跳过创建，保留人工修改。PowerShell 在项目根目录执行以下命令。

```powershell
foreach ($v in '31.2','32','33','34','35') {
    if ($v -in '31.2','32','34') {
        if (!(Test-Path "art-local/whale/v$v/whale-v$v.blend")) {
            blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- "--v$v" create
            if ($LASTEXITCODE) { throw "create V$v" }
        }
        foreach ($op in 'probe','candidate') {
            blender -b --factory-startup --python-exit-code 1 -P tools/whale_wardrobe.py -- "--v$v" $op
            if ($LASTEXITCODE) { throw "$op V$v" }
        }
    }
    node tools/whale_delivery.mjs "--v$v"
    if ($LASTEXITCODE) { throw "delivery V$v" }
}
foreach ($target in 'desktop','headset') {
    $file = if ($target -eq 'desktop') { 'whale-desktop.glb' } else { 'whale-portrait.glb' }
    $dir = "build/portraits/v35/$target"
    $model = "$dir/$file"
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_silhouette.py -- $model --half-steps
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_smile.py -- $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_seated.py -- $model
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_tail.py -- v35 $target
    blender -b --factory-startup --python-exit-code 1 -P tools/check_whale_transitions.py -- $model
    node tools/check_vrm_motion.mjs $model --arms --face --dynamics --emphasis --physics --gaze --turns --stance --digits --lap --hem --fingers --expression
    node tools/check_vrm_motion.mjs $model --dynamics --emphasis --follow
    node tools/check_vrm_motion.mjs $model --dynamics --emphasis --overlays
    node tools/check_vrm_motion.mjs $model --lap --hem --digits
    node tools/check_whale_exit.mjs $model
    node tools/check_whale_interruptions.mjs $model --html "$dir/interruptions.html" --json > "$dir/interruptions.json"
    node tools/check_whale_finish34.mjs $model "build/portraits/v33/$target/$file"
}
```

**极端叠加单独运行。** 下列命令保留非零退出码。V35 两档各 491 / 4,670 个姿态出现发袖相交，V31.1 为 1,545 个。工作 48、睡眠 41、跳舞 34，优先逐帧核对。不能根据离线相交次数推断头显可见的时间占比。

```powershell
node tools/check_vrm_motion.mjs build/portraits/v35/desktop/whale-desktop.glb --dynamics --emphasis --overlays --sleeves
node tools/check_vrm_motion.mjs build/portraits/v35/headset/whale-portrait.glb --dynamics --emphasis --overlays --sleeves
```

**V35 离线结果。** 下表的样本量按单档统计。两档分别检查。头显 GLB 使用电脑加载器，追视和回放采用桌面控制器。设备实测另记。

| 复测项 | 结果与限制 |
|---|---|
| 基础和连续运动 | 5,676 个发袖姿态无相交。基础、连续追视、关闭动态模拟各 3,704 个样本通过，常规叠加 4,670 个样本通过。待机和倾听的骨盆横移分别为 35 和 27 毫米，站立脚底滑动均小于 0.02 毫米 |
| 眼睛与嘴型 | 900 个眼部检查无虹膜和眼白漏边，问候 32、说话 33、组合 484 个样本无下齿穿出。实机音画同步待验 |
| 下裙与鲸尾 | 3,161 个尾裙姿态及 160 个动作切换未命中下裙相交、尾根脱开或尾鳍相交。与 V31.1 比较日常摆尾的幅度、弧长与峰值不变 |
| 跪坐接触 | 左右掌面到布面的距离分别为 7.43、5.95 毫米，袖口最近点为 3.0、2.8 毫米。围裙透空 0 / 2,112，后摆透空 745 / 10,268。围裙展开与收回 178 个采样没有新增跨层接触，围裙内部仍有 257 个新增相交面配对。起身交线有 84 个中点从至少一个检查角度可见，不能据此认定整裙无穿插 |
| 打断与回摆 | 各 36 组连续回放及 11 个起点 × 2 档帧率的裙尾退出通过。30 Hz 下，挥手转倾听的最大腕部角速度 583 度每秒。起身最大反向位移 39.51 → 14.71 毫米，现位于左肩第 9 帧。72 Hz 下左肩第 21 帧仍有 4.08 毫米，腕部角速度峰值约 2,069 → 2,084 度每秒 |
| 材质和体积 | 桌面 40,350,076 字节，头显 26,344,644 字节。相对 V33 两端均只增 456 字节。各 134,399 个三角形、25 次绘制、19 张贴图，最大 4096 × 4096。同机 720 方图、预热 5 帧后 31 帧读回中位数，桌面 8.2 → 8.8 毫秒，标准 glTF 预览头显文件 8.3 → 8.1 毫秒。受并行检查影响，不用于推断实际帧率 |

本机 `build/portraits/v35/index.html` 提供原画和两个模型同机位参照、动作选段与材质复看。`review.html` 可同步旋转 V31.1 与 V35，支持 17 处动作定位、慢放和逐帧。原画与模型的视角和站姿有差别。V35 的空闲手更靠近裙边，双脚仍较对称，短卷侧面有前伸感。时长 18 秒的 `V35-motion.mp4` 是离线动作选段，未启用实时追视与布料。各档 `interruptions.html` 可复核连续切换，`finish34/index.html` 可复核明暗背景。先按[三轮验收](docs/WHALE_ACCEPTANCE.md)确认是否采用，所有个人资源和产物留在本机。

## 分版验收

V30.3 之后的计划见[精修方案与验收条件](docs/WHALE_PLAN.md)。[接触分布](docs/WHALE_PLAN.md#baseline)对应 V30.3 两档候选，新增采样与该基线分开统计。完成状态以[任务书](TASKS.md#whale-next)为准。

| 版本 | 制作内容 | 评审重点 |
|---|---|---|
| V22 | 建立可编辑母版、三视图和比例初稿 | 比较肩、腰、上下身和裙幅，核对形态键可逆及骨架完整 |
| V23 | 从腰口到下摆重建连续外裙 | 检查侧缝、边界环、法线、UV 和抓取后的开裂 |
| V24 | 内衬、衬裙、蕾丝与包边 | 单独查看裙装内部，站立与跪坐时没有可见空洞和穿插 |
| V24.1–V24.60 | 补齐躯干、校准比例、重建手脚、服装分离、碰撞适配、接触与裙装修正 | 依次完成[身体重建任务](TASKS.md#大肥鱼--blender-制作)，记录未连接部位和运行时裁剪范围 |
| V25 | 肩颈、肘腕与指骨绑定 | 抬手、翻掌和握拳时保留体积，检查袖口 |
| V26 | 站姿与全身 IK | 复测重心、鞋底滑动、膝盖方向及手掌接触 |
| V27 | 动作精修与授权动捕重定向 | 对比预备、发力、缓冲、循环和被打断时的姿态 |
| V28 | 发束与多层服装物理 | 检查转头、坐下、起身及不同帧率的碰撞和回弹 |
| V29 | 卡通材质和灯光 | 固定机位比较面部明暗、发丝高光、描边和布料层次 |
| V30 | 双端整合 | 记录头显帧时、内存、加载、触碰、语音同步与动作打断 |

## 导出与回退

先在工程副本中烘焙选定的造型调整，保留运行时表情和控制轨道。只导出运行时使用的网格和骨架，排除参考物、相机和灯光。候选 GLB 放入评审目录，核对蒙皮、顶点颜色、骨骼名、动作名、时长、表情和贴图。保留 `jawLevel`、`blinkLevel`、`gazeLevel`、`gazePitch` 及客户端识别的模型标记。

按 [资源检查流程](ASSETS.md) 对候选文件做动作与叠加回归，再分别使用桌面渲染器和头显加载。Blender 视图不能代替设备验收。未通过时保留旧运行包和对应工程。未经确认不替换稳定模型，不上传 Vibe Lab。
