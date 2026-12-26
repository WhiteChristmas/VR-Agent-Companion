# 角色资源与来源

| 文件 | 来源与用途 |
| --- | --- |
| `whale.glb`、`dragon.glb` | 本仓库程序化生成的原版角色，复用动作和口型。可从源码重新生成。 |
| `naiwa.glb`、`naiwa-gaga.wav` | 现有奶蛙模型和合成口头禅。沿用原有来源和限制，见 [README](README.md)。 |
| `*-portrait.glb` | 用户本机可选形象。大肥鱼有独立骨骼和口型层，白龙娘为静态。禁止提交到本仓库，也不要公开带这些文件的安装包、构建目录和截图。 |
| 本地参考音频、模型权重、录音与语音样本 | 保存在被 Git 忽略的本地目录。仅使用有权使用的文件。 |

## 静态形象署名

- DeepSeek 鲸鱼女仆。原型来自[上善无形](https://space.bilibili.com/4456176)，女仆装及 DeepSeek 设计来自 [ZipZipPipe](https://www.pixiv.net/users/18604994)。[原作视频](https://www.bilibili.com/video/BV1tE9XBbErS/?t=5)。模型馆按 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) 分享，保留署名、非商业、相同方式共享和修改标记。
- GPT 白龙娘。设计来自 ZipZipPipe 的[《AI 娘化》](https://www.pixiv.net/artworks/148186519)与[原作视频](https://www.bilibili.com/video/BV1tE9XBbErS/?t=23)。按模型馆说明限署名、非商业展示，未确认独立模型再分发许可。
- 3D 改编来自 [AI Girls 3D v1.0.0](https://github.com/dora2114/ai-girls-3d/releases/tag/v1.0.0)，由 Tripo 辅助生成。参见[上游署名与条件](https://github.com/dora2114/ai-girls-3d/blob/main/NOTICE.md)。本地处理做几何减面、法线和朝向调整，保留原贴图与生成器标记。结合用户提供的大肥鱼全身参考加入骨骼蒙皮与动作，形象改作沿用 CC BY-NC-SA 4.0。无官方合作关系。

## 本地准备

从上游取得适用的 `deepseek-classic.glb` 和 `chatgpt-classic.glb`，放入 `build/portraits/`。在仓库根目录运行以下命令。脚本仅接受对应版本校验值匹配的文件。

```powershell
npm.cmd install --prefix build/portraits --no-save --ignore-scripts --no-audit --no-fund meshoptimizer@1.3.0
node tools/prepare_portraits.mjs
git check-ignore app/src/main/assets/whale-portrait.glb app/src/main/assets/dragon-portrait.glb
```

随后按[开发手册](DEVELOPMENT.md)重建两端。桌面打包脚本选取本地文件，VR 在加载失败时回退到原版。准备公共构建时使用干净检出并核对资源，不要从个人工作区直接发布。
