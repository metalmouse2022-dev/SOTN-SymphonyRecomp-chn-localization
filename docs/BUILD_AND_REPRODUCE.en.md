# Build & Reproduction Guide

[简体中文](BUILD_AND_REPRODUCE.md) | **English**

This guide walks through reproducing both the **portable Windows x64 Simplified Chinese build** and the **native Android ARM64 zh-CN APK** from a clean checkout using your own legally owned US PS1 disc image, open-source fonts, and standard toolchains.

## 1. Prerequisites

| Tool / Dependency | Recommended Version | Purpose |
| :--- | :--- | :--- |
| `.NET 10 SDK` | `10.0.x` (plus `android` workload for APK) | Build PC `win-x64` & Android `net10.0-android` |
| `JDK` | `17` | Android packaging & signing |
| `Android SDK` | `platforms/android-34`, `android-36`, `build-tools/34.0.0`, `platform-tools` | Build APK & run `adb` |
| `Python` | `3.10+` (`pip install pillow`) | Export bindings, decompile scripts, build font atlas |
| `Git` | `2.40+` | Clone baseline commits & `git apply` patches |
| `chdman` (optional) | MAME tools | Lossless `.cue/.bin` → `.chd` compression (`-c cdzl,cdfl`) |

> Keep toolchains and build outputs on a secondary drive when possible; see [`scripts/env.example.ps1`](../scripts/env.example.ps1).

## 2. Clone Upstream Baselines & Apply Patches

In a local workspace (e.g., `D:\sotn_build\`):

```powershell
# 1. Clone upstream repo + RecompOne submodule at exact baseline commits
git clone --recursive https://github.com/BlackLabelHQ/SymphonyRecomp.git
git -C SymphonyRecomp checkout 441a78a247a1de67c9d531b5bde70e967d4bdb94
git -C SymphonyRecomp/RecompOne checkout a210ab9be4f2edc2b70276d72150a04d9dd85d6c

# 2. Check and apply both final text-only patches (assuming this repo is at .\sotn-zh-docs\)
git -C SymphonyRecomp apply --check .\sotn-zh-docs\patches\symphonyrecomp-zh-cn-android.patch
git -C SymphonyRecomp apply .\sotn-zh-docs\patches\symphonyrecomp-zh-cn-android.patch

git -C SymphonyRecomp\RecompOne apply --check .\sotn-zh-docs\patches\recompone-zh-cn-android.patch
git -C SymphonyRecomp\RecompOne apply .\sotn-zh-docs\patches\recompone-zh-cn-android.patch
```

## 3. Supply Your US Disc & Run Initial Recompilation

1. Place your legally owned US PS1 disc image (`SLUS-00067`) inside `SymphonyRecomp\disc\` following upstream naming rules (`.cue/.bin` or `.chd`).
2. Run upstream `windows_initial_build.bat` (or invoke `RecompOne` per upstream README) once to generate `SymphonyRecomp\generated\`.

## 4. Generate the Simplified Chinese Pack (`translations/zh-CN/`)

> No extracted game text or finished translations are distributed in this repository. Use the tools below to generate the pack locally from your own `translation_bindings.json`:

```powershell
# 1. Export the 3,165 US baseline string templates & stats
python .\sotn-zh-docs\tools\01_export_bindings_template.py `
  --bindings .\SymphonyRecomp\assets\translation\translation_bindings.json `
  --out-dir .\work

# 2. Decompile the 21 cutscene scripts to YAML
python .\sotn-zh-docs\tools\decompile_scripts.py `
  --bindings .\SymphonyRecomp\assets\translation\translation_bindings.json `
  --out-dir .\work\scripts_en

# 3. (Optional) Run batch draft translation with your own Gemini API key, then review carefully
$env:GEMINI_API_KEY = "YOUR_API_KEY_HERE"
python .\sotn-zh-docs\tools\translate_sotn.py `
  --work-dir .\work `
  --glossary .\sotn-zh-docs\templates\glossary.json

# 4. Rasterize the font atlas with a 12px Simplified Chinese pixel font
python .\sotn-zh-docs\tools\03_build_zh_font_atlas.py `
  --font "D:\fonts\FusionPixel-12px-zh_hans.ttf" `
  --strings .\work\strings_zh_cn.json `
  --scripts-dir .\work\scripts_zh `
  --bindings .\SymphonyRecomp\assets\translation\translation_bindings.json `
  --font-size 12 `
  --pack-dir .\SymphonyRecomp\translations\zh-CN
```

> [!TIP]
> Passing `--font-size 12` with a true 12px pixel font enables 1-bit `pixel-crop` mode automatically for crisp, unstretched in-game glyphs.

## 5. Package the Portable Windows x64 Build

```powershell
.\sotn-zh-docs\scripts\package_pc_zh.ps1 `
  -RepoDir .\SymphonyRecomp `
  -OutDir .\dist\pc-zh-CN `
  -SettingsTemplate .\sotn-zh-docs\templates\pc_default_settings.json
```

- Optional flags: `-ShadersDir "D:\shaders"` (copies into `user\shaders`), `-LocalDiscBin` + `-LocalDiscCue` (attaches a local disc via NTFS HardLink with zero extra disk writes).
- Automatically runs `app\sotn.exe --verify-lang zh-CN` and root `sotn.exe --verify-lang zh-CN` with `DOTNET_ROOT` cleared.

## 6. Build the Native Android ARM64 APK

1. **Add launcher icons (required)**: Supply your own PNG icons under `SymphonyRecomp\Android\Resources\mipmap*\` (see [`patches/README.en.md`](../patches/README.en.md)).
2. **Optional bundled CHD**: Place your legally owned US `.chd` at `..\iso\usa.chd` as referenced by `RecompOne.SoTN.Android.csproj` (or adjust the path; without it you can still import via `DiscImporter`). Recommended `chdman` command:
   ```powershell
   chdman createcd -i "USA.cue" -o "usa.chd" -c cdzl,cdfl
   ```
3. **Optional shaders**: Place GLES 3.0-safe `scanline` / `crt-easymode` / `crt-lottes` under `..\shaders\` (avoid desktop `crt-geom.slang`).
4. **Configure env vars & build:**
   ```powershell
   # Copy scripts/env.example.ps1 to a private local file and edit paths
   . .\my_env.ps1
   .\sotn-zh-docs\scripts\package_android_zh.ps1 `
     -RepoDir .\SymphonyRecomp `
     -OutApk .\dist\android-zh-CN\sotn-zh-CN-arm64.apk
   ```

## 7. Deploy & Debug on Android Hardware

```powershell
# Install signed Release APK
adb install -r .\dist\android-zh-CN\sotn-zh-CN-arm64.apk

# If not bundled inside the APK, push CHD to app-private external storage
adb push .\usa.chd /sdcard/Android/data/com.castle.sotn.zhcn/files/disc/

# Monitor runtime logs
adb logcat -s mono-stdout:V AndroidRuntime:E RecompOne:V
```
