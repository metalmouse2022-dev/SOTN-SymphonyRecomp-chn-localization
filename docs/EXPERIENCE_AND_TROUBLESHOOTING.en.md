# Troubleshooting & Optimization Handbook

[简体中文](EXPERIENCE_AND_TROUBLESHOOTING.md) | **English**

Real bugs, root causes, and verified fixes encountered while building the portable Windows PC and native Android ARM64 Simplified Chinese builds of *Castlevania: Symphony of the Night* (`SymphonyRecomp`).

## 1. Garbled, Missing, or Corrupted Glyphs

| Symptom | Root Cause | Fix |
| :--- | :--- | :--- |
| **Blurry/broken small text** | Anti-aliased 14px vector glyphs downscaled to `12×12` with 4bpp quantization dropped strokes | Use a 1-bit `12px` monospace pixel font with 1:1 `pixel-crop` for `≤12px` text |
| **Invisible text on `sel` save/prompt screens** | Original 8×8 font uses `CLUT 0x0196`, where index `15` is transparent and the real foreground is **`6`** (`0x6738`) | Map `SmallPaletteLevels = [0,0,0,6,6,6,6,6,6]` |
| **Item names turn into item icons in equipment menu** | `DrawSmallTextDra` sets `0x80137614 = 0` and ends with hardcoded `func_800F53D4(0x1E)`, switching away from glyph cache `TPage 0x1C` | Keep `0x80137614 = 1` per glyph sprite and remove the hardcoded trailing `0x1E` switch |
| **Footer prompt bar shows katakana garbage** | Single characters go through `MenuDrawChar` rather than `MenuDrawStr` | Hook `MenuDrawChar` with a 2-byte lead-byte state machine |
| **Cutscene actor names garbled or hidden** | (1) 17 cutscene modules use distinct function names; (2) `+0x18/+0x19` sizes on `0x80086FEC` are `U8`, not `U16`; (3) `+0x32` is `drawMode` (`0x0008` = `DRAW_HIDE`), so writing width `12` hid sprites; (4) `RecompOne.Recompiler` `Variant` branch skipped `PostHookTargets` | (1) Hook all 17 exact functions; (2) use `ReadU8/WriteU8`; (3) toggle visibility with `& ~0x0008` / `\| 0x0008`; (4) fix `FunctionEmmiter.cs` so `Variant` invokes `PostHook` before returning |
| **Pickup / enemy corner banners show garbage** | All 54 maps write raw `glyph8` bytes directly into the shared sprite chain (`0x80097414` head, `0x80097410` timer) without handling `0xE8..0xFD` | Intercept in `CornerTextMarks.cs` on every `TilemapRenderedEvent`, merge 2-byte CJK glyphs (`TPage 0x1C`), hide trail nodes (`+0x32 \|= 0x0008`), auto-fit/align box, and check VRAM `GuardWord` every frame |
| **Dynamic VRAM corruption of cached glyphs** | PS1 dynamic texture loads can overwrite `TPage 0x1C` | Store a non-zero `GuardWord` + offset per slot in the 100-slot LRU cache; invalidate immediately on mismatch |
| **Built-in Randomizer disabled on zh-CN build** | `RandoPatch.cs` hardcodes `0x801A78B4 == 0x75706E49` (`"Inpu"`), misclassifying translated titles as `PresetId.Unknown` | Add `TextPatches.IsPatched` + `IsVanillaSelTitle` to accept both vanilla and patched title bytes |
| **`--verify-lang` failure / cutscene jumps off** | (1) 7 overlapping tail-pool slices in `text.sel.*`; (2) changed string lengths shifted 32 `SCRIPT_SWITCH`/`SCRIPT_UNKNOWN_15` targets | (1) Drop overlapping slice keys; (2) recompute & patch all 32 jump targets at compile time |

## 2. Android GLES 3.0 Black Screen, Blending & Shaders

| Symptom | Root Cause | Fix |
| :--- | :--- | :--- |
| **Audio plays, no errors, black screen (Adreno 650)** | (1) `GlCore.InitGl()` attached `0×0` `_presentTex` to FBO without rebinding after `EnsurePresentSize()` `TexImage2D`, and missed `ClampToEdge`; (2) `Gl33Vram.WriteRect` didn't select `Texture0`; (3) `RenderDirectDisplay` didn't reset `ColorMask` / `BindSampler(0, 0)` | Rebind `FramebufferTexture2D` + set `ClampToEdge` in `EnsurePresentSize`; bind `Texture0` first in `WriteRect`; reset `ColorMask(true×4)` & `BindSampler(0, 0)` before direct present |
| **`GL_INVALID_OPERATION` on texture upload** | GLES 3.0 lacks `UNSIGNED_SHORT_1_5_5_5_REV` and rejects `Rgba8` + `UnsignedShort5551` | Use `Rgb5A1 + UnsignedShort5551` with `GlesColorHelper` (`ABGR1555 ↔ RGBA5551`) for 16-bit VRAM, and `Rgba8 + UnsignedByte` for TrueColor |
| **Invisible semi-transparent objects / bad shadows** | GLES 3.0 lacks dual-source blending (`Src1Color`/`Src1Alpha`), and opaque writes must preserve PS1 STP/Mask bits | Set `uniform int uGlesBlend = 1` only when blending, carrying blend factor in `FragColor.a = BlendColor.r` for all 4 PS1 blend modes; set `0` on opaque draws to keep STP bits |
| **Shader compilation failure on GLES 3.0** | `noperspective`, uniform initializers, `layout(location=0, index=1)` are unsupported; desktop `crt-geom.slang` uses non-const global initializers and 2D arrays | Translate to `#version 300 es` + `highp`, strip `noperspective` & uniform defaults in `GlShaders` and `SlangSource.ToGl`; use ES 3.0-safe `scanline` / `crt-easymode` / `crt-lottes` on Android |

## 3. Crashes & Build Failures

| Symptom | Root Cause | Fix |
| :--- | :--- | :--- |
| **Instant Android crash: `UnsatisfiedLinkError: MainActivity.n_onCreate`** | **.NET 10 Android Release defaults to `AndroidEnableMarshalMethods=true`**, which omits `mono.android.Runtime.register(...)` when trimming is disabled (`PublishTrimmed=false` / `AndroidLinkMode=None`) | Set `<AndroidEnableMarshalMethods>false</AndroidEnableMarshalMethods>` in `.csproj`, clean `obj/`, rebuild, and verify `Runtime.register` exists in `MainActivity.java` |
| **PC `PublishSingleFile=true` crash (`NullReferenceException`)** | Silk.NET fails to resolve `glfw3.dll` from single-file extraction, falling back to `_headless = true` (`GpuHle.Backend == null`) | Use a tiny root WinExe launcher (`sotn.exe`) + separate `app/` publish folder |
| **Dual-target `-r win-x64` fails with `NU1102: Mono.win-x64`** | Shared library unconditionally sets `<TargetFrameworks>net10.0;net10.0-android</TargetFrameworks>`, forwarding `-r win-x64` to Android | Filter `<TargetFrameworks>` by `$(RuntimeIdentifier)` and exclude `Android/**;mods/**` in desktop `.csproj` |
| **C# `ImplicitUsings` name collisions** | Android implicit namespaces collide with `Sotn.Button`, `System.IO.Path`, `Android.Views.Axis` | Add explicit `using` aliases |

## 4. PC & Android Tuning Notes

1. **Portable PC layout**: Relative paths only; auto-detects discs in `disc/` (auto-generating `.cue` for single `.bin` files); keeps saves/config/shaders/logs under `user/`; fullscreen Big Picture defaults with startup update check off.
2. **Fast Android CHD boot**: `chdman createcd -c cdzl,cdfl` shrinks the ~556 MB US disc to ~380 MB losslessly with fast Deflate decompression. Pair with `<AndroidStoreUncompressedFileExtensions>.chd</AndroidStoreUncompressedFileExtensions>` and 2 MB buffered temp-to-atomic extraction on first launch (**0.64s** measured on Snapdragon 865 / Android 13).
3. **Handheld/mobile UX**:
   - Default `2x` render scale (sharp 12px glyphs, locked 60fps on Snapdragon 865) + `LowLatency`/`UrgentAudio` `AudioTrack`.
   - `OrientationEventListener` with **550ms debounce** + hysteresis + floating toggle (auto / landscape / portrait), full `configChanges` so rotation never recreates the Activity; portrait view docks to the top edge leaving room for virtual controls.
   - Independent normalized drag-and-drop touch layouts for landscape & portrait; clears input on `OnPause`/`ACTION_CANCEL`/menu/hide to prevent stuck buttons; dual SDL + Android `KeyEvent/MotionEvent` gamepad support with `setDefaultFocusHighlightEnabled(false)`.
   - Native `Switch` text is hard to read under `Theme.NoTitleBar.Fullscreen`; replaced with high-contrast custom pill toggles.
