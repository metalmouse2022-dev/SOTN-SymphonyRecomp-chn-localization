# 实战排错与调优经验手册

**简体中文** | [English](EXPERIENCE_AND_TROUBLESHOOTING.en.md)

本手册汇总了构建《恶魔城：月下夜想曲》（SymphonyRecomp）PC 便携简中版与 Android ARM64 原生简中版过程中踩过并彻底定位的真实 Bug 与解法。

## 一、各类乱码 / 缺失 / 花字 Bug 排错记录

| 现象 | 根因 | 解法 |
| :--- | :--- | :--- |
| **小字模糊、散点、发虚** | 14px 抗锯齿矢量字缩放到 `12×12` 且 4bpp 灰度量化丢失笔画 | 12px 及以下改用 1-bit 等宽点阵字体 + `pixel-crop` 1:1 裁切，零插值拉伸 |
| **`sel` 存档/按键提示文字完全隐形** | 原版 8×8 字体使用 `CLUT 0x0196`，索引 `15` 在 `sel` 场景全透明，原生前景有效索引是 **`6`** (`0x6738`) | 固定 4bpp 字模调色板映射 `SmallPaletteLevels = [0,0,0,6,6,6,6,6,6]` |
| **装备栏道具名变成彩色物品图标** | `DrawSmallTextDra` 将 `0x80137614` 置 `0` 并在末尾硬编码 `func_800F53D4(0x1E)`，把缓存于 `TPage 0x1C` 的中文字模强切回 `0x1E`（道具图标页） | 绘制每个中文精灵保持 `0x80137614 = 1`，移除尾部硬编码 `0x1E` 切换 |
| **底部操作栏片假名乱码** | 底部栏单字走 `MenuDrawChar` 而非 `MenuDrawStr` | 同步 Hook `MenuDrawChar` 接管双字节引导字节状态机 |
| **剧情对话框角色名乱码或隐形** | ① 17 个剧情模块角色名函数名各异（如 `BO2_DrawCutsceneActorName`）；② `0x80086FEC` 精灵结构 `+0x18/+0x19` 宽高是 `U8` 而非 `U16`；③ `+0x32` 是 `drawMode`（`bit 3 = 0x0008` 为 `DRAW_HIDE`），误写入字宽 `12` 会触发隐藏；④ `RecompOne.Recompiler` 的 `Variant` 分支提前 `return` 跳过了 `PostHookTargets` | ① 全量 Hook 17 个精确函数名；② 改用 `ReadU8/WriteU8` 读写宽高；③ 显隐位改为 `& ~0x0008` / `\| 0x0008`；④ 修正 `FunctionEmmiter.cs` 让 `Variant` 路径先执行 `PostHook` 再返回 |
| **捡道具左下角蓝框 / 打怪右下角红框名称乱码** | 全 54 张地图的 `BottomCornerText_*` 直接把 `glyph8` 字节写入共享精灵链（头索引 `0x80097414`、计时器 `0x80097410`），未识别 `0xE8..0xFD` 双字节中文 | 在每帧 `TilemapRenderedEvent`（`CornerTextMarks.cs`）统一拦截合并双字节为 `12×12` 字模（`TPage 0x1C`），隐藏尾字节节点（`+0x32 \|= 0x0008`），按实宽自动收缩并左/右对齐背景框，且停留期间每帧校验 VRAM `GuardWord` 自愈 |
| **菜单/对话文字动态被 VRAM 覆盖花字** | PS1 动态加载纹理可能覆写缓存区 `TPage 0x1C` | 100 槽 LRU 缓存为每槽记录非零 `GuardWord` 及偏移，命中前直接比对 `gpu.Vram[guardIdx]`，失效立即清槽重传 |
| **随机模式在中文版中被误禁用** | `RandoPatch.cs` 硬编码检测 `0x801A78B4 == 0x75706E49`（英文 `"Inpu"`），中文标题触发 `PresetId.Unknown` | 新增 `TextPatches.IsPatched` 与 `IsVanillaSelTitle` 同时认可原版与已打补丁的译文 |
| **`--verify-lang` 报错 / 剧情跳转错位** | ① `text.sel.*` 存在 7 处尾池子切片重叠；② 翻译长度改变导致 `SCRIPT_SWITCH`/`SCRIPT_UNKNOWN_15` 跳转偏移漂移 | ① 移除重叠子切片键；② 编译期自动重算并回填全部 32 处脚本跳转目标偏移 |

## 二、Android GLES 3.0 黑屏 / 混合 / 着色器排错记录

| 现象 | 根因 | 解法 |
| :--- | :--- | :--- |
| **有声音、无报错但全程黑屏（Adreno 650）** | ① `GlCore.InitGl()` 对 `0×0` 未分配存储的 `_presentTex` 绑定 FBO，后续 `EnsurePresentSize()` 调用 `TexImage2D` 后未重绑 `FramebufferTexture2D`，且缺失 `TextureWrapS/T = ClampToEdge`；② `Gl33Vram.WriteRect` 未显式切回 `TextureUnit.Texture0`；③ `RenderDirectDisplay` 未重置 `ColorMask` 与 `BindSampler(0, 0)` | 在 `EnsurePresentSize` 补齐 `ClampToEdge` 与重绑 `FramebufferTexture2D`；`WriteRect` 首行切 `Texture0`；直接呈现前重置 `ColorMask(true×4)` 与 `BindSampler(0, 0)` |
| **GLES 3.0 纹理创建失败（`GL_INVALID_OPERATION`）** | GLES 3.0 不支持桌面 `UNSIGNED_SHORT_1_5_5_5_REV`，且禁止 `InternalFormat.Rgba8` 与 `UnsignedShort5551` 混用 | 16 位 VRAM 改用 `Rgb5A1 + UnsignedShort5551` 并通过 `GlesColorHelper` 做 `ABGR1555 ↔ RGBA5551` 转换；`TrueColor` 时改用 `Rgba8 + UnsignedByte` |
| **半透明物体（烛台/吊灯）隐形或阴影错乱** | GLES 3.0 无双源混合（`Src1Color/Src1Alpha`），且不透明写入必须保留 PS1 STP/Mask 位，不能被混合因子污染 | 仅在开启混合时置 `uniform int uGlesBlend = 1`，由 `FragColor.a = BlendColor.r` 承载混合系数，匹配 PS1 四种混合模式（`0: SrcAlpha/OneMinusSrcAlpha`, `1&3: SrcAlpha/One`, `2: ReverseSubtract`）；不透明路径置 `0` 保留原生 STP 位 |
| **着色器在 GLES 3.0 编译失败** | GLES 3.0 不支持 `noperspective`、uniform 声明带初始值、`layout(location=0, index=1)`；部分桌面 `.slang`（如 `crt-geom`）含全局非 const 初始化器与二维数组 | `GlShaders` 统一转译 `#version 300 es` + `highp` 精度、剥离 `noperspective` 与 uniform 初始值；`SlangSource.ToGl` 在 `#if ANDROID` 输出 ES 3.0 头；安卓端选用 ES 3.0 原生兼容的 `scanline` / `crt-easymode` / `crt-lottes` |

## 三、闪退 / 构建失败排错记录

| 现象 | 根因 | 解法 |
| :--- | :--- | :--- |
| **Android APK 启动秒闪退：`UnsatisfiedLinkError: MainActivity.n_onCreate`** | **.NET 10 Android Release 默认开启 `AndroidEnableMarshalMethods=true`**，但禁用裁剪（`PublishTrimmed=false` / `AndroidLinkMode=None`）时生成的 `MainActivity.java` 既省略 `mono.android.Runtime.register(...)` 又未生成静态 Marshal 绑定 | 在 Android `.csproj` 添加 `<AndroidEnableMarshalMethods>false</AndroidEnableMarshalMethods>` 并清理 `obj/` 重编，核查 `MainActivity.java` 出现 `Runtime.register` |
| **PC 单文件版（`PublishSingleFile=true`）启动闪退 `NullReferenceException`** | Silk.NET 无法从单文件自解压目录解析 `glfw3.dll`，导致 `HostWindow` 回退 `_headless = true`、`GpuHle.Backend == null` | 放弃 `PublishSingleFile=true`，改为根目录极简 WinExe 启动器 `sotn.exe` + `app/` 独立发布目录，根目录零杂物 |
| **双目标项目编 PC `-r win-x64` 报 `NU1102: Mono.win-x64 not found`** | 共享库同时写死 `<TargetFrameworks>net10.0;net10.0-android</TargetFrameworks>`，`-r win-x64` 被透传到 `net10.0-android` 目标 | 按 `$(RuntimeIdentifier)` 条件筛选 `<TargetFrameworks>`（桌面 RID 仅编 `net10.0`，安卓 RID 仅编 `net10.0-android`）；同时在 PC `.csproj` 的 `DefaultItemExcludes` 排除 `Android/**;mods/**` |
| **C# `ImplicitUsings` 命名冲突** | Android 项目隐式引入 `Android.Widget`/`Android.Graphics`/`Android.Hardware`，与 `Sotn.Button`、`System.IO.Path`、`Android.Views.Axis` 冲突 | 使用精确 `using` 别名（`using Button = Sotn.Button;`、`using Path = System.IO.Path;`、`using Axis = Android.Views.Axis;`） |

## 四、PC & Android 移植调优经验

1. **PC 绿色便携架构**：全相对路径运行，自动识别 `disc/` 下镜像（含单 `.bin` 自动合成 `.cue`），运行时生成的配置、记忆卡、着色器、日志统一收纳进 `user/`，默认全屏大屏幕模式并关闭启动更新弹窗。
2. **Android 镜像无损压缩与快启**：用 `chdman createcd -c cdzl,cdfl` 可将约 556 MB 美版原盘无损压至约 380 MB（Deflate 硬件级解压，读盘不卡顿）；APK 对 `.chd` 配 `<AndroidStoreUncompressedFileExtensions>.chd</AndroidStoreUncompressedFileExtensions>` 免二次压缩；首次启动后台 2 MB 缓冲流式释放到临时文件校验后原子改名，在骁龙 865 / Android 13 掌机实测仅 **0.64 秒** 完成，二次启动秒进。
3. **移动端/掌机体验打磨**：
   - 默认渲染倍率 `2x`（保证 12px 像素中文锐利且骁龙 865 稳 60fps），`AudioTrack` 启用 `LowLatency` + `UrgentAudio` 线程优先级。
   - **陀螺仪 + 旋屏按钮**：`OrientationEventListener` + **550ms 防抖** + 角度滞回，配常驻悬浮切换按钮（自动陀螺仪 / 锁定横屏 / 锁定竖屏），完整声明 `configChanges` 旋屏不重建 Activity；竖屏画面贴顶避让刘海，下半屏留给虚拟手柄。
   - **虚拟按键与实体手柄**：横/竖屏独立归一化坐标拖动编辑；`OnPause`/`ACTION_CANCEL`/开菜单/隐藏按键时立刻清空输入防卡键；SDL + Android `KeyEvent/MotionEvent` 双保险接入实体手柄，并递归调 `setDefaultFocusHighlightEnabled(false)` 消除安卓焦点框。
   - **深色主题 UI 避坑**：`Theme.NoTitleBar.Fullscreen` 下原生 `Switch` 文字呈暗黑色难以辨识，改用自绘高对比度胶囊按钮（翡翠绿/深灰带描边）。
