# 从零复现与构建指南

**简体中文** | [English](BUILD_AND_REPRODUCE.en.md)

本指南说明如何在**零游戏资源仓库**之外，使用你合法自备的美版 PS1 光盘镜像、开源字体与标准工具链，完整复现 **PC 绿色便携简中版** 与 **Android ARM64 原生简中 APK**。

## 1. 环境依赖

| 工具 / 依赖 | 推荐版本 | 用途 |
| :--- | :--- | :--- |
| `.NET 10 SDK` | `10.0.x`（Android 需安装 `android` workload） | 编译 PC `win-x64` 与 Android `net10.0-android` |
| `JDK` | `17` | Android Gradle / 打包 / 签名 |
| `Android SDK` | `platforms/android-34`、`android-36`，`build-tools/34.0.0`，`platform-tools` | 构建 APK 与 `adb` 调试 |
| `Python` | `3.10+`（含 `Pillow`：`pip install pillow`） | 导出词条、反编译脚本、生成字库图集 |
| `Git` | `2.40+` | 克隆基线源码与 `git apply` 补丁 |
| `chdman`（可选） | MAME 工具集 | 将美版 `.cue/.bin` 压制为 `.chd`（推荐 `-c cdzl,cdfl`） |

> 建议将工具链与中间产物放在非 C 盘（如 `D:\toolchain`），环境变量参考 [`scripts/env.example.ps1`](../scripts/env.example.ps1)。

## 2. 克隆上游基线并应用纯文本补丁

在你的本地工作目录（例如 `D:\sotn_build\`）下执行：

```powershell
# 1. 克隆上游仓库及 RecompOne 子模块，并切到精确基线
git clone --recursive https://github.com/BlackLabelHQ/SymphonyRecomp.git
git -C SymphonyRecomp checkout 441a78a247a1de67c9d531b5bde70e967d4bdb94
git -C SymphonyRecomp/RecompOne checkout a210ab9be4f2edc2b70276d72150a04d9dd85d6c

# 2. 假设本仓库位于 .\sotn-zh-docs\，校验并应用两份最终纯文本补丁
git -C SymphonyRecomp apply --check .\sotn-zh-docs\patches\symphonyrecomp-zh-cn-android.patch
git -C SymphonyRecomp apply .\sotn-zh-docs\patches\symphonyrecomp-zh-cn-android.patch

git -C SymphonyRecomp\RecompOne apply --check .\sotn-zh-docs\patches\recompone-zh-cn-android.patch
git -C SymphonyRecomp\RecompOne apply .\sotn-zh-docs\patches\recompone-zh-cn-android.patch
```

## 3. 自备美版镜像并执行初始静态重编译

1. 将合法自备的美版 PS1 镜像（`SLUS-00067`）放入 `SymphonyRecomp\disc\`（文件名按上游 `README.md` 要求，如 `.cue/.bin` 或 `.chd`）。
2. 先运行一次上游 `windows_initial_build.bat`（或按上游 README 调用 `RecompOne`）生成 `SymphonyRecomp\generated\` 静态重编译 C# 源码。

## 4. 生成简体中文语言包（`translations/zh-CN/`）

> 本仓库不分发任何游戏提取文本或成品译文。以下工具用于从你本地的 `translation_bindings.json` 起步生成语言包：

```powershell
# 1. 导出 3,165 条美版基准词条模板与编码统计
python .\sotn-zh-docs\tools\01_export_bindings_template.py `
  --bindings .\SymphonyRecomp\assets\translation\translation_bindings.json `
  --out-dir .\work

# 2. 反编译 21 个过场脚本为 YAML
python .\sotn-zh-docs\tools\decompile_scripts.py `
  --bindings .\SymphonyRecomp\assets\translation\translation_bindings.json `
  --out-dir .\work\scripts_en

# 3. （可选）使用自己的 Gemini API Key 调用批量初译脚本，随后务必人工润色校对
$env:GEMINI_API_KEY = "YOUR_API_KEY_HERE"
python .\sotn-zh-docs\tools\translate_sotn.py `
  --work-dir .\work `
  --glossary .\sotn-zh-docs\templates\glossary.json

# 4. 使用自备 12px 简体点阵字体光栅化字库图集并生成语言包
python .\sotn-zh-docs\tools\03_build_zh_font_atlas.py `
  --font "D:\fonts\FusionPixel-12px-zh_hans.ttf" `
  --strings .\work\strings_zh_cn.json `
  --scripts-dir .\work\scripts_zh `
  --bindings .\SymphonyRecomp\assets\translation\translation_bindings.json `
  --font-size 12 `
  --pack-dir .\SymphonyRecomp\translations\zh-CN
```

> [!TIP]
> 仅当使用合法的 `12px` 像素字体并传 `--font-size 12` 时，`03_build_zh_font_atlas.py` 会自动开启 1-bit `pixel-crop` 零拉伸模式，保证游戏内小字清晰锐利。

## 5. 打包 Windows PC 绿色便携简中版

```powershell
.\sotn-zh-docs\scripts\package_pc_zh.ps1 `
  -RepoDir .\SymphonyRecomp `
  -OutDir .\dist\pc-zh-CN `
  -SettingsTemplate .\sotn-zh-docs\templates\pc_default_settings.json
```

- 可选参数：`-ShadersDir "D:\shaders"`（拷入 `user\shaders`）、`-LocalDiscBin` + `-LocalDiscCue`（仅用 NTFS 硬链接挂载测试镜像，零额外磁盘写入）。
- 脚本会在不设置 `DOTNET_ROOT` 的干净环境下自动运行 `app\sotn.exe --verify-lang zh-CN` 与根目录 `sotn.exe --verify-lang zh-CN` 验证。

## 6. 构建 Android ARM64 原生简中 APK

1. **补齐图标资源（必需）**：向 `SymphonyRecomp\Android\Resources\mipmap*\` 放入自备 PNG 图标（详见 [`patches/README.md`](../patches/README.md)）。
2. **可选内置 CHD**：如希望首启自动释放镜像，可将自备美版 `.chd` 放在 `RecompOne.SoTN.Android.csproj` 所引用的 `..\iso\usa.chd` 位置（或修改该 `.csproj` 资产路径；不放则仍可通过 `DiscImporter` 手动导入）。推荐压缩参数：
   ```powershell
   chdman createcd -i "USA.cue" -o "usa.chd" -c cdzl,cdfl
   ```
3. **可选着色器**：在 `..\shaders\` 放置 GLES 3.0 兼容的 `scanline` / `crt-easymode` / `crt-lottes`（避免桌面 `crt-geom.slang`）。
4. **配置环境变量并构建：**
   ```powershell
   # 先复制并修改 scripts/env.example.ps1 为本地私有副本
   . .\my_env.ps1
   .\sotn-zh-docs\scripts\package_android_zh.ps1 `
     -RepoDir .\SymphonyRecomp `
     -OutApk .\dist\android-zh-CN\sotn-zh-CN-arm64.apk
   ```

## 7. Android 真机部署与排障命令

```powershell
# 安装签名后的 Release APK
adb install -r .\dist\android-zh-CN\sotn-zh-CN-arm64.apk

# 如未内置 CHD，可将镜像手动推送至应用外部目录（免全局存储权限）
adb push .\usa.chd /sdcard/Android/data/com.castle.sotn.zhcn/files/disc/

# 抓拍关键运行时日志
adb logcat -s mono-stdout:V AndroidRuntime:E RecompOne:V
```
