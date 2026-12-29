# Text-Only Source Patches

[简体中文](README.md) | **English**

This directory holds the two **final text-only Unified Diff patches** for the [`BlackLabelHQ/SymphonyRecomp`](https://github.com/BlackLabelHQ/SymphonyRecomp) ecosystem. Zero binaries, disc images, fonts, shader sources, or extracted game translations are included.

> [!WARNING]
> Upstream `BlackLabelHQ/SymphonyRecomp` strictly forbids AI-generated Issues or PRs. These patches are strictly for personal local study and builds—do not submit AI-generated changes upstream.

## Patch Inventory & Exact Baselines

| Patch File | Target Repository | Upstream Base Commit | Diff Stat |
| :--- | :--- | :--- | :--- |
| [`symphonyrecomp-zh-cn-android.patch`](symphonyrecomp-zh-cn-android.patch) | `BlackLabelHQ/SymphonyRecomp` | `441a78a247a1de67c9d531b5bde70e967d4bdb94` | **31 files** (`+4,941 / -881`) |
| [`recompone-zh-cn-android.patch`](recompone-zh-cn-android.patch) | `BlackLabelHQ/RecompOne` (submodule) | `a210ab9be4f2edc2b70276d72150a04d9dd85d6c` | **30 files** (`+2,927 / -2,165`) |

## Summary of Changes

### 1. `symphonyrecomp-zh-cn-android.patch`

- **zh-CN Font & Rendering Engine**: `patches/translation/FontPatches.cs`, `TextCodec.cs`, `DialogueFont.cs`, `GameLanguage.cs`, `LanguagePacks.cs`, `TextPatches.cs`, `config/patches/translation.json`
  - Implements `sotn-glyph-8` 2-byte encoding (`0xE8..0xFD`), 100-slot `TPage 0x1C` LRU cache, and VRAM `GuardWord` self-healing;
  - Fixes `sel` scene `CLUT 0x0196` foreground palette index to `6`;
  - Hooks all 17 cutscene actor-name functions, footer `MenuDrawChar`, Master Librarian shop `func_us_801B1064`, and all 54 `BottomCornerText` maps (`CornerTextMarks.cs`).
- **Native Android ARM64 Project**: `RecompOne.SoTN.Android.csproj`, `Android/AndroidManifest.xml`, `Android/MainActivity.cs`, `Android/MenuSheet.cs`, `Android/TouchOverlayView.cs`, `Android/AndroidSettings.cs`, `Android/DiscImporter.cs`, `Android/Resources/mipmap-anydpi-v26/icon.xml`, `Android/Resources/values/colors.xml`.
- **Portable PC & Randomizer UX**: `Program.cs`, `RecompOne.SoTN.csproj`, `assets/languages.json`, `misc/AboutPanel.cs`, `misc/DiscCheck.cs`, `patches/rando/{RandoOptions,RandoPanel,RandoPatch,Randomizer,SaveLoadManager}.cs`, etc. (includes `rando.auto_enable`, `IsVanillaSelTitle` + `TextPatches.IsPatched` for translated title strings, and full Android native Randomizer controls & seed editor).

### 2. `recompone-zh-cn-android.patch`

- **Recompiler Fix**: `RecompOne.Recompiler/CodeGen/FunctionEmmiter.cs` (ensures `PostHook` runs before returning from the `Variant` branch).
- **Android GLES 3.0 & Dual Input**: `GlCore.cs`, `GlDisplayRt.cs`, `GlShaders.cs`, `GlesColorHelper.cs`, `SlangSource.cs`, `Gl33Vram.cs`, `GpuBackendFactory.cs`, `Audio.cs`, `HostWindow.cs`, `Controller.cs`, `InputManager.cs`.
- **Relative Paths & Shell UI zh-CN**: `RuntimeOptions.cs`, `Settings.cs`, `SystemSettings.cs`, `MemoryCard.cs`, `ShaderManager.cs`, `BigPictureOptions.cs`, `ShellHeader.cs`, `RecompOne.UI/Assets/languages.json`, etc.

## Stripped Binary Icons (Supply Your Own)

To keep the repository 100% plain text with zero potentially copyrighted icon artwork, the submodule pointer and the following 8 binary icon files were excluded from the patch:

- `assets/icon/SymphonyRecomp.ico` (PC icon; upstream provides its own default)
- `Android/Resources/mipmap/icon.png`
- `Android/Resources/mipmap-mdpi/icon.png`
- `Android/Resources/mipmap-hdpi/icon.png`
- `Android/Resources/mipmap-xhdpi/icon.png`
- `Android/Resources/mipmap-xxhdpi/icon.png`
- `Android/Resources/mipmap-xxxhdpi/icon.png`
- `Android/Resources/mipmap-xxxhdpi/icon_fg.png`

> [!NOTE]
> `Android/AndroidManifest.xml` references `@mipmap/icon`. Before building the Android APK, place your own PNG icons into the `Android/Resources/mipmap*/` directories above (or update `icon.xml` / `AndroidManifest.xml` to point to your own icon resource).

## Applying the Patches

```powershell
git clone --recursive https://github.com/BlackLabelHQ/SymphonyRecomp.git
git -C SymphonyRecomp checkout 441a78a247a1de67c9d531b5bde70e967d4bdb94
git -C SymphonyRecomp/RecompOne checkout a210ab9be4f2edc2b70276d72150a04d9dd85d6c

# Dry-run check, then apply
git -C SymphonyRecomp apply --check ..\patches\symphonyrecomp-zh-cn-android.patch
git -C SymphonyRecomp apply ..\patches\symphonyrecomp-zh-cn-android.patch

git -C SymphonyRecomp\RecompOne apply --check ..\..\patches\recompone-zh-cn-android.patch
git -C SymphonyRecomp\RecompOne apply ..\..\patches\recompone-zh-cn-android.patch
```

## License Isolation

Original modifications in these patches are covered by the root [MITNC-1.1](../LICENSE). Context lines belonging to upstream `BlackLabelHQ/SymphonyRecomp` and `BlackLabelHQ/RecompOne` (MIT License) remain under their original licenses.
