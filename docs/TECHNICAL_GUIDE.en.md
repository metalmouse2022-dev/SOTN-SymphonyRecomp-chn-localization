# Technical Architecture & Source-Level Guide

[简体中文](TECHNICAL_GUIDE.md) | **English**

Based on direct inspection of `BlackLabelHQ/SymphonyRecomp` (baseline `441a78a` / v1.3.0p) and `BlackLabelHQ/RecompOne` (baseline `a210ab9`), this guide explains the Simplified Chinese rendering architecture, full-scene hooks, Randomizer compatibility fixes, and native Android ARM64 GLES 3.0 port.

## 1. Why NTSC-U (`SLUS-00067`) Is the Only Valid Base Disc

- `SymphonyRecomp`'s function maps (`config/funcmaps/*.json`), patch addresses (`config/patches/*.json`), and translation bindings (`assets/translation/translation_bindings.json`) are all hardcoded to the **North American PS1 release (`SLUS-00067`)**.
- Placing a Japanese or fan-translated disc directly in `disc/` causes symbol/address mismatches and crashes.
- **Dual-disc workflow**: Always keep the US image as the base in `disc/`. If you legally own another regional reference disc, inspect it offline with [`tools/02_inspect_jp_zh_iso.py`](../tools/02_inspect_jp_zh_iso.py) without touching `disc/`.

## 2. Built-In Translation System & 4 String Encodings

`assets/translation/translation_bindings.json` defines **3,165 string IDs** and **21 cutscene scripts**:

| Encoding | Occurrences | Typical Usage | Native CJK Support | Final Solution |
| :--- | :---: | :--- | :--- | :--- |
| `sotn-glyph-8` | 1,803 | Item/equip/enemy names, menus, corner banners | Limited to 255 1-byte slots | **2-byte `0xE8..0xFD` extension** + 100-slot `TPage 0x1C` LRU cache & full hooks |
| `ascii` | 1,369 | Descriptions, hints, shop/menu text | Via BIOS KROM | `TextCodec.cs` UTF-8 → virtual 16-bit code + `bios-fallback` |
| `shift-jis` | 753 | Full-width descriptions, UI & map text | Via BIOS KROM | Same (`Krom2RawAdd` path) |
| `sotn-menu-stat` | 2 | `dra` stat labels (`ATDEF`) | Keep untouched | Leave as `ＡＴＤＥＦ` |

> Shell UI strings (settings, Randomizer, QoL toggles) live in `assets/languages.json` and `RecompOne.UI/Assets/languages.json`, both updated with Simplified Chinese entries.

## 3. Bypassing BIOS ROM Limits via `bios-fallback`

1. **Standard BIOS ROM capacity is small**: `font1` (523 glyphs) + `font2` (3,029 glyphs) total only 3,552 `16×15` 1-bit slots (30 bytes each).
2. **`bios-fallback` (`FontPatches.KromGlyph`)**: `config/patches/translation.json` attaches a pre-hook on `Krom2RawAdd` in `main`. Any virtual 16-bit code present in `FontPack.FallbackGlyphs` writes its 30-byte bitmap directly to `0x800AC914` and returns that address, bypassing BIOS ROM size and Shift-JIS range checks.
3. **Cutscene scripts (`DialogueFont.cs`)**: Natively supports `type: "utf8"` using a PNG atlas. Hard layout bounds:
   - `visibleLines`: `1..4` (final pack uses `4`)
   - `lineSpacing`: `8..16`
   - `visibleLines * lineSpacing <= textHeight` (`textHeight <= 72`, final pack uses `48`)
   - `textWidth <= 192` (~15–16 `12×12` CJK glyphs per line)
4. **Relocation heap**: `0x80400000..0x80500000` (1 MB). Entries with `pointers` or `reader` of `menu`/`message` relocate automatically; fixed-slot entries must stay within byte budget (checked by `tools/translate_sotn.py`).

## 4. Final `sotn-glyph-8` Engine (vs. Early 3-Byte Draft)

`templates/csharp_patches/ZhCnCodecAndFontHook_Reference.cs` preserves the early `0xFE, hi, lo` 3-byte prototype. The final patch [`patches/symphonyrecomp-zh-cn-android.patch`](../patches/symphonyrecomp-zh-cn-android.patch) uses a tighter, safer design:

- **Compact 2-byte `0xE8..0xFD` encoding**: Lead bytes avoid valid single-byte glyphs and the `0xFF 0x00` terminator, cutting CJK length to 2 bytes per glyph.
- **100-slot `TPage 0x1C` LRU cache + VRAM `GuardWord` self-healing**:
  - Dynamically uploads `12×12` bitmap glyphs to `TPage 0x1C`;
  - Stores a non-zero `GuardWord` and VRAM offset per slot; before reusing a cached slot, checks `gpu.Vram[guardIdx]` and invalidates immediately if game textures overwrote the area.
- **`sel` scene transparent CLUT fix**: Save/button prompts use `CLUT 0x0196` where index `15` is transparent and the real foreground index is **`6`** (`0x6738`). Fixed via `SmallPaletteLevels = [0,0,0,6,6,6,6,6,6]`.
- **Full-scene hook matrix**:
  - `DrawSmallTextDra`: keeps `0x80137614 = 1` and removes the trailing hardcoded `func_800F53D4(0x1E)` icon-page switch;
  - Footer prompt bar: hooks `MenuDrawChar` with a 2-byte lead-byte state machine;
  - 17 cutscene actor-name functions: hooks each exact symbol, fixes `+0x18/+0x19` sprite size to `U8`, and updates `+0x32` visibility bit via `& ~0x0008` / `| 0x0008`;
  - 54 `BottomCornerText` maps (`CornerTextMarks.cs`): intercepts the shared sprite chain (`0x80097414` head, `0x80097410` timer) on every `TilemapRenderedEvent`, merges 2-byte CJK glyphs, resizes/aligns the banner box, and verifies `GuardWord` every frame;
  - Master Librarian shop: hooks `func_us_801B1064`.
- **Recompiler fix**: `RecompOne.Recompiler/CodeGen/FunctionEmmiter.cs` returned early in its `Variant` branch without invoking `PostHookTargets`; the patch ensures `PostHook` runs before returning.

## 5. Randomizer Auto-Enable & Translated Title Compatibility

Upstream `RandoPatch.cs` checks whether `0x801A78B4` equals `0x75706E49` (ASCII `"Inpu"` from `Input "RICHTER" to play`) to identify a vanilla title screen. Once translated into Chinese, this check misclassifies the game as `PresetId.Unknown` and blocks the built-in Randomizer.

The final patch fixes this by:
1. Adding `TextPatches.IsPatched(overlay, address, memory)` to verify whether the current bytes match an applied translation patch;
2. Adding `IsVanillaSelTitle(IMemory m)` in `RandoPatch.cs` to accept either `"Inpu"` or a verified translation patch;
3. Adding `rando.auto_enable` and `TryAutoApply`, plus full Randomizer toggles & seed editing in Android's native `MenuSheet.cs`.

## 6. Android ARM64 / GLES 3.0 Port Notes

- **Dual-target conditional TFMs**: Filters `<TargetFrameworks>` by `$(RuntimeIdentifier)` and excludes `Android/**;mods/**` in the desktop `.csproj`.
- **GLES 3.0 rendering & blending**: Rebinds FBO and sets `ClampToEdge` after `EnsurePresentSize`; selects `Texture0` in `Gl33Vram.WriteRect`; uses `Rgb5A1 + UnsignedShort5551` with `GlesColorHelper` (`ABGR1555 ↔ RGBA5551`); toggles `uniform int uGlesBlend` to preserve PS1 STP bits on opaque draws while emulating all 4 semi-transparency blend modes.
- **`.NET 10` JNI fix**: Sets `<AndroidEnableMarshalMethods>false</AndroidEnableMarshalMethods>` so Release builds with trimming disabled retain `mono.android.Runtime.register(...)` instead of crashing with `UnsatisfiedLinkError`.
- **Mobile/handheld UX**: `OrientationEventListener` with 550ms debounce & hysteresis + floating rotation toggle; per-orientation normalized drag-and-drop touch overlay editor; input clearing on pause/`ACTION_CANCEL`/hide to prevent stuck buttons; recursive focus-highlight disable for physical gamepads.
