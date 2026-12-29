# 技术架构与源码级机制详解

**简体中文** | [English](TECHNICAL_GUIDE.en.md)

本文档基于对 `BlackLabelHQ/SymphonyRecomp`（基线 `441a78a` / v1.3.0p）与 `BlackLabelHQ/RecompOne`（基线 `a210ab9`）的实际源码剖析与最终补丁实现整理，说明中文化、全场景渲染 Hook、随机模式兼容与 Android ARM64 GLES 3.0 移植的核心设计。

## 1. 为什么必须以美版 NTSC（SLUS-00067）作为唯一底盘

- `SymphonyRecomp` 的函数映射表（`config/funcmaps/*.json`）、全部补丁地址（`config/patches/*.json`）以及翻译绑定表（`assets/translation/translation_bindings.json`）均硬绑定于 **美版 PS1（Castlevania: Symphony of the Night USA, SLUS-00067）**。
- 直接把日版或日版汉化镜像放入 `disc/` 会导致符号与内存地址错位崩溃。
- **双盘协同策略**：始终以美版镜像为运行与重编译底盘；如用户合法拥有其他语言参考盘，可用 [`tools/02_inspect_jp_zh_iso.py`](../tools/02_inspect_jp_zh_iso.py) 离线分析目录与候选文本，绝不覆盖 `disc/`。

## 2. 内置翻译系统与 4 类字符串编码剖析

`assets/translation/translation_bindings.json` 共登记 **3,165 条字符串 ID** 与 **21 个过场脚本**，编码分布如下：

| 编码类型 (`encoding`) | 出现次数 | 典型用途 | 原生中文支持 | 最终实现方案 |
| :--- | :---: | :--- | :--- | :--- |
| `sotn-glyph-8` | 1,803 | 道具名、装备名、敌人名、部分菜单与角标 | 受限于单字节 255 格 | **双字节扩展 `0xE8..0xFD`** + `TPage 0x1C` 100 槽 LRU 缓存与全场景 Hook |
| `ascii` | 1,369 | 道具说明、系统提示、商店/菜单文本 | 可走 BIOS KROM | `TextCodec.cs` UTF-8 → 虚拟 16-bit 码 + `bios-fallback` |
| `shift-jis` | 753 | 含全角符号的说明、UI 与地图提示 | 可走 BIOS KROM | 同上（统一走 `Krom2RawAdd`） |
| `sotn-menu-stat` | 2 | `dra` 菜单状态栏 `ATDEF` 专用字形 | 保持原样 | 不改动（保留 `ＡＴＤＥＦ`） |

> 提示：外壳菜单（设置、随机模式、QoL 选项等）使用 `assets/languages.json` 与 `RecompOne.UI/Assets/languages.json`（均已补齐简体中文键与翻译）。

## 3. 字库突破与 `bios-fallback` 无限字库后门

1. **标准 BIOS ROM 容量有限**：`font1`（523 字）与 `font2`（3,029 字）合计仅 3,552 格 `16×15` 单色点阵（每字 30 字节）。
2. **`bios-fallback`（`FontPatches.KromGlyph`）**：`config/patches/translation.json` 已在 `main` 模块 `Krom2RawAdd` 入口挂载 `pre` 补丁。只要传入的虚拟 16-bit 码点命中 `FontPack.FallbackGlyphs`，就会直接将 30 字节点阵写入 `0x800AC914` 并返回地址，**彻底绕过 BIOS 容量与 Shift-JIS 编码范围限制**。
3. **过场对白脚本（`DialogueFont.cs`）**：原生支持 `type: "utf8"`，通过 PNG 图集按 Unicode 渲染。布局硬约束：
   - `visibleLines`: `1..4`（最终包使用 `4`）
   - `lineSpacing`: `8..16`
   - `visibleLines * lineSpacing <= textHeight`（`textHeight <= 72`，最终包使用 `48`）
   - `textWidth <= 192`（每行约 15～16 个 `12×12` 汉字）
4. **文本重定位堆**：`0x80400000..0x80500000`（1 MB 扩展内存）。含 `pointers` 数组或 `reader` 为 `menu`/`message` 的词条在超长时自动重定位；无指针固定槽位需控制字节预算（见 `tools/translate_sotn.py`）。

## 4. `sotn-glyph-8` 最终方案（演进自早期 3 字节草案）

仓库 `templates/csharp_patches/ZhCnCodecAndFontHook_Reference.cs` 保留了早期的 `0xFE, hi, lo` 三字节转义原型；在实际落地过程中，最终补丁 [`patches/symphonyrecomp-zh-cn-android.patch`](../patches/symphonyrecomp-zh-cn-android.patch) 升级为更紧凑、兼容性更高的方案：

- **紧凑双字节编码 `0xE8..0xFD`**：高字节避开原版有效单字节与 `0xFF 0x00` 结束符，每个汉字仅占 2 字节，显著减少固定槽位溢出。
- **`TPage 0x1C` 100 槽 LRU 缓存 + VRAM `GuardWord` 自愈**：
  - 将光栅化后的 `12×12` 简体点阵字模动态写入 `TPage 0x1C`；
  - 每槽记录非零 `GuardWord` 与 VRAM 偏移；命中缓存前先比对 `gpu.Vram[guardIdx]`，一旦被游戏动态纹理覆写立即清槽重传，彻底根治花字。
- **`sel` 场景透明调色板修正**：存档/按键提示使用 `CLUT 0x0196`，其中索引 `15` 为全透明，有效前景色为索引 **`6`**（`0x6738`），因此固定 4bpp 字模映射 `SmallPaletteLevels = [0,0,0,6,6,6,6,6,6]`。
- **全场景精确 Hook 矩阵**：
  - `dra` 装备栏 `DrawSmallTextDra`：保持 `0x80137614 = 1`，移除末尾硬编码切回道具图标页 `0x1E` 的 `func_800F53D4(0x1E)`；
  - 底部操作栏：同步 Hook `MenuDrawChar` 处理双字节引导字节状态机；
  - 17 个剧情模块角色名：逐一精准 Hook 对应函数，修正 `0x80086FEC` 精灵结构 `+0x18/+0x19` 为 `U8` 宽高，并将 `+0x32` 显隐位改为 `& ~0x0008` / `| 0x0008`；
  - 54 张地图角标（`CornerTextMarks.cs`）：在每帧 `TilemapRenderedEvent` 统一拦截共享精灵链（头索引 `0x80097414`、计时器 `0x80097410`），合并双字节为 `12×12` 字模并按实宽收缩背景框、左/右对齐且每帧校验 `GuardWord`；
  - 图书馆管理员商店：Hook `func_us_801B1064` 渲染商品列表中文。
- **重编译器底层修复**：`RecompOne.Recompiler/CodeGen/FunctionEmmiter.cs` 的 `Variant` 分支原本提前 `return` 跳过了 `PostHookTargets`，补丁修正为先执行 `PostHook` 再返回，否则部分角色名 Hook 永不触发。

## 5. 内置随机模式（Randomizer）自动启用与汉化兼容修复

原版 `RandoPatch.cs` 通过直接比较内存地址 `0x801A78B4` 是否等于 `0x75706E49`（即英文 `"Inpu"`，`Input "RICHTER" to play`）来判断当前是否为未修改的原版标题。一旦界面被翻译为中文，原检测就会误判为“未知外部预设”（`PresetId.Unknown`）并禁用随机模式。

最终补丁中的修复：

1. 在 `patches/translation/TextPatches.cs` 增加 `IsPatched(overlay, address, memory)`，校验当前字节是否匹配已应用的译文补丁；
2. 在 `patches/rando/RandoPatch.cs` 新增 `IsVanillaSelTitle(IMemory m)` 同时认可原版 `"Inpu"` 与已打补丁的译文；
3. 在 `RandoOptions.cs` / `Randomizer.cs` 增加 `rando.auto_enable` 与 `TryAutoApply`，并在 Android 端 `MenuSheet.cs` 原生菜单中集成完整随机模式开关、随机种子生成与手动输入弹窗。

## 6. Android ARM64 / GLES 3.0 适配要点

- **双目标条件编译**：根据 `$(RuntimeIdentifier)` 筛选 `<TargetFrameworks>`，并在 PC `.csproj` 的 `DefaultItemExcludes` 排除 `Android/**;mods/**`。
- **GLES 3.0 渲染与混合**：`GlCore.cs` 补齐 `EnsurePresentSize` 后的 FBO 重绑与 `ClampToEdge`；`Gl33Vram.WriteRect` 强制切回 `Texture0`；16-bit VRAM 改用 `Rgb5A1 + UnsignedShort5551` 并经 `GlesColorHelper` 做 `ABGR1555 ↔ RGBA5551` 转换；通过 `uniform int uGlesBlend` 区分不透明 STP 位保留与 PS1 四种半透明混合模式（`Alpha` / `Add` / `ReverseSubtract` / `QuarterAdd`）。
- **`.NET 10` JNI 避坑**：`RecompOne.SoTN.Android.csproj` 显式设置 `<AndroidEnableMarshalMethods>false</AndroidEnableMarshalMethods>`，防止 Release 无裁剪模式下省略 `mono.android.Runtime.register(...)` 导致启动即 `UnsatisfiedLinkError`。
- **移动/掌机交互**：`OrientationEventListener` 550ms 防抖 + 角度滞回 + 悬浮一键旋屏按钮；横/竖屏独立归一化虚拟按键拖动编辑器；失焦/`ACTION_CANCEL`/隐藏按键时立刻清空输入防卡键；递归禁用焦点框以适配实体手柄。
