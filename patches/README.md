# 纯文本源码补丁说明

**简体中文** | [English](README.en.md)

本目录存放两份面向 [`BlackLabelHQ/SymphonyRecomp`](https://github.com/BlackLabelHQ/SymphonyRecomp) 生态的**最终版纯文本 Unified Diff 补丁**，不含任何二进制文件、光盘镜像、字体、着色器源码或翻译成品文本。

> [!WARNING]
> 上游 `BlackLabelHQ/SymphonyRecomp` 明确禁止任何 AI 生成的 Issue 或 PR。以下补丁仅用于个人本地学习与构建，请勿向上游仓库提交 AI 生成的改动。

## 补丁清单与精确基线

| 补丁文件 | 目标仓库 | 上游基线 Commit | 规模统计 |
| :--- | :--- | :--- | :--- |
| [`symphonyrecomp-zh-cn-android.patch`](symphonyrecomp-zh-cn-android.patch) | `BlackLabelHQ/SymphonyRecomp` | `441a78a247a1de67c9d531b5bde70e967d4bdb94` | **31 文件**（`+4,941 / -881`） |
| [`recompone-zh-cn-android.patch`](recompone-zh-cn-android.patch) | `BlackLabelHQ/RecompOne`（子模块） | `a210ab9be4f2edc2b70276d72150a04d9dd85d6c` | **30 文件**（`+2,927 / -2,165`） |

## 改动内容概览

### 1. `symphonyrecomp-zh-cn-android.patch`

- **简中字库与渲染引擎**：`patches/translation/FontPatches.cs`、`TextCodec.cs`、`DialogueFont.cs`、`GameLanguage.cs`、`LanguagePacks.cs`、`TextPatches.cs`、`config/patches/translation.json`
  - 实现 `sotn-glyph-8` 双字节扩展（`0xE8..0xFD`）、`TPage 0x1C` 100 槽 LRU 缓存与 VRAM `GuardWord` 自愈；
  - 修正 `sel` 场景 `CLUT 0x0196` 前景索引为 `6`；
  - Hook 17 个剧情角色名函数、底部操作栏 `MenuDrawChar`、图书馆管理员商店 `func_us_801B1064` 与 54 张地图角标 `CornerTextMarks.cs`。
- **Android ARM64 原生工程**：`RecompOne.SoTN.Android.csproj`、`Android/AndroidManifest.xml`、`Android/MainActivity.cs`、`Android/MenuSheet.cs`、`Android/TouchOverlayView.cs`、`Android/AndroidSettings.cs`、`Android/DiscImporter.cs`、`Android/Resources/mipmap-anydpi-v26/icon.xml`、`Android/Resources/values/colors.xml`
- **PC 便携与随机模式增强**：`Program.cs`、`RecompOne.SoTN.csproj`、`assets/languages.json`、`misc/AboutPanel.cs`、`misc/DiscCheck.cs`、`patches/rando/{RandoOptions,RandoPanel,RandoPatch,Randomizer,SaveLoadManager}.cs` 等（含启动自动启用随机模式、`IsVanillaSelTitle` + `TextPatches.IsPatched` 兼容已汉化标题字符串，以及 Android 原生菜单随机选项与种子编辑）。

### 2. `recompone-zh-cn-android.patch`

- **重编译器修复**：`RecompOne.Recompiler/CodeGen/FunctionEmmiter.cs`（`Variant` 分支返回前补齐 `PostHook` 执行）。
- **Android GLES 3.0 与双输入**：`GlCore.cs`、`GlDisplayRt.cs`、`GlShaders.cs`、`GlesColorHelper.cs`、`SlangSource.cs`、`Gl33Vram.cs`、`GpuBackendFactory.cs`、`Audio.cs`、`HostWindow.cs`、`Controller.cs`、`InputManager.cs`。
- **便携路径与 UI 简中**：`RuntimeOptions.cs`、`Settings.cs`、`SystemSettings.cs`、`MemoryCard.cs`、`ShaderManager.cs`、`BigPictureOptions.cs`、`ShellHeader.cs`、`RecompOne.UI/Assets/languages.json` 等。

## 主动剥离的二进制图标（需自行准备）

为确保仓库 100% 纯文本且不含任何潜在版权图标素材，生成补丁时已显式排除子模块指针与以下 8 个二进制图标文件：

- `assets/icon/SymphonyRecomp.ico`（PC 图标，上游仓库自带原版；若自定义请本地替换）
- `Android/Resources/mipmap/icon.png`
- `Android/Resources/mipmap-mdpi/icon.png`
- `Android/Resources/mipmap-hdpi/icon.png`
- `Android/Resources/mipmap-xhdpi/icon.png`
- `Android/Resources/mipmap-xxhdpi/icon.png`
- `Android/Resources/mipmap-xxxhdpi/icon.png`
- `Android/Resources/mipmap-xxxhdpi/icon_fg.png`

> [!NOTE]
> `Android/AndroidManifest.xml` 中引用了 `@mipmap/icon`，因此构建 Android APK 前**必须**自行向上述 `Android/Resources/mipmap*/` 目录放入自备 PNG 图标（或修改 `icon.xml` / `AndroidManifest.xml` 指向你自己的图标资源）。

## 应用补丁命令

```powershell
git clone --recursive https://github.com/BlackLabelHQ/SymphonyRecomp.git
git -C SymphonyRecomp checkout 441a78a247a1de67c9d531b5bde70e967d4bdb94
git -C SymphonyRecomp/RecompOne checkout a210ab9be4f2edc2b70276d72150a04d9dd85d6c

# 先校验再应用
git -C SymphonyRecomp apply --check ..\patches\symphonyrecomp-zh-cn-android.patch
git -C SymphonyRecomp apply ..\patches\symphonyrecomp-zh-cn-android.patch

git -C SymphonyRecomp\RecompOne apply --check ..\..\patches\recompone-zh-cn-android.patch
git -C SymphonyRecomp\RecompOne apply ..\..\patches\recompone-zh-cn-android.patch
```

## 许可隔离

补丁文件中的原创改动部分适用仓库根目录 [MITNC-1.1](../LICENSE)；涉及上游 `BlackLabelHQ/SymphonyRecomp` 与 `BlackLabelHQ/RecompOne`（MIT License）的上下文行仍受其各自原有许可约束。
