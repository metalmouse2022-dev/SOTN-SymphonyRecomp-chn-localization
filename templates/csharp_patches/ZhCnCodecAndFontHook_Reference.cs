// NOTE: 本文档为早期设计原型参考（采用 0xFE 三字节转义草案）；最终完整实现（0xE8..0xFD 双字节 + TPage 0x1C 100 槽 LRU + VRAM GuardWord）见 patches/symphonyrecomp-zh-cn-android.patch。
// ============================================================================
// ZhCnCodecAndFontHook_Reference.cs
// 供 Google Antigravity 参考集成到 patches/translation/TextCodec.cs 与 FontPatches.cs
//
// 核心解决两大问题：
// 1. ascii / shift-jis 字符串：加载 translations/<pack>/fonts/zh_charmap.json，
//    将 UTF-8 简体中文动态编码为虚拟 16-bit 码点（0xE040..0xFCFC），
//    由已有的 FontPatches.KromGlyph (Krom2RawAdd pre-hook) 直接返回 16x15 点阵。
// 2. sotn-glyph-8 字符串（1,803 条道具/装备/敌人名）：
//    突破单字节 255 格上限，使用 3 字节转义 [0xFE, hi, lo] 编码汉字，
//    并配合 dra/sel 小字绘制函数 Hook 直接向 GPU VRAM 绘制汉字点阵。
// ============================================================================

using System.Text;
using System.Text.Json;
using RecompOne.Runtime.Context;
using RecompOne.Runtime.Memory;

namespace Recompiled.Translation;

internal sealed class ZhCharMap
{
    public Dictionary<int, ushort> RuneToKrom { get; } = [];
    public Dictionary<int, int> RuneToIndex { get; } = [];
    public Dictionary<int, int> IndexToRune { get; } = [];

    public bool IsEnabled => RuneToKrom.Count > 0;

    public static ZhCharMap Load(string packRoot)
    {
        var map = new ZhCharMap();
        string path = Path.Combine(packRoot, "fonts", "zh_charmap.json");
        if (!File.Exists(path)) return map;

        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        foreach (var prop in doc.RootElement.EnumerateObject())
        {
            if (string.IsNullOrEmpty(prop.Name)) continue;
            int rune = char.ConvertToUtf32(prop.Name, 0);
            ushort krom = (ushort)prop.Value.GetProperty("kromCode").GetInt32();
            int index = prop.Value.GetProperty("glyphIndex").GetInt32();
            map.RuneToKrom[rune] = krom;
            map.RuneToIndex[rune] = index;
            map.IndexToRune[index] = rune;
        }
        return map;
    }

    /// <summary>
    /// 替换 TextCodec.AddText 中的编码逻辑：
    /// 优先用 zh_charmap.json 输出虚拟 16-bit 码点（大端序，匹配 PS1 Shift-JIS 读取顺序），
    /// 未命中时回退至原 CP932 编码。
    /// </summary>
    public void EncodeKromText(List<byte> bytes, string text, Encoding cp932)
    {
        foreach (var rune in text.EnumerateRunes())
        {
            if (rune.Value is >= 0xE000 and <= 0xE0FF)
            {
                bytes.Add((byte)(rune.Value - 0xE000));
            }
            else if (rune.Value < 0x80)
            {
                bytes.Add((byte)rune.Value);
            }
            else if (RuneToKrom.TryGetValue(rune.Value, out ushort code))
            {
                bytes.Add((byte)(code >> 8));
                bytes.Add((byte)(code & 0xFF));
            }
            else
            {
                bytes.AddRange(cp932.GetBytes(TextCodec.Cp932Aliases(rune.ToString())));
            }
        }
    }

    /// <summary>
    /// 扩展 sotn-glyph-8 编码：
    /// 遇到汉字时输出 [0xFE, hi, lo]（hi/lo 均避开 0x00 与 0xFF，范围 0x01..0xFE），
    /// 确保原版以 0xFF 0x00 判定结尾的逻辑与字符串长度扫描不受破坏。
    /// </summary>
    public bool TryEncodeGlyph8Rune(List<byte> bytes, Rune rune)
    {
        if (!RuneToIndex.TryGetValue(rune.Value, out int index)) return false;
        int hi = (index / 254) + 1;
        int lo = (index % 254) + 1;
        bytes.Add(0xFE);
        bytes.Add(checked((byte)hi));
        bytes.Add(checked((byte)lo));
        return true;
    }

    public bool TryDecodeGlyph8Escape(byte hi, byte lo, out int rune)
    {
        int index = (hi - 1) * 254 + (lo - 1);
        return IndexToRune.TryGetValue(index, out rune);
    }
}

/*
 * ============================================================================
 * sotn-glyph-8 绘制 Hook 接入步骤（供 Antigravity 执行 Milestone 2 时对照）：
 *
 * 1. 在 PC 端运行一次 RecompOne 生成 SoTN_dra.cs 与 SoTN_sel.cs。
 * 2. 在生成的代码中搜索引用 0x800DEC54 (dra 中 item.0.name) 或 0x801A9B0C (sel 中 item.0.name)
 *    以及读取 0xFF 结束符的文本绘制函数（如 DrawSmallText / RenderMenuString）。
 * 3. 在 config/patches/translation.json 中为该函数添加 pre-hook：
 *    { "overlay": "dra", "function": "<定位到的函数名>", "mode": "pre", "target": "Recompiled.Translation.FontPatches.DrawSmallTextZh" }
 * 4. 在 DrawSmallTextZh(CpuContext c, IMemory m) 中：
 *    - 扫描参数字符串指针（通常在 c.A0 或结构体字段）是否包含 0xFE 字节；
 *    - 若不含 0xFE，直接 return true 交给原版绘制（零性能损耗，兼容英文）；
 *    - 若包含 0xFE，调用 DialogueFont.Find(rune, false) 取出 12x12 像素点阵，
 *      仿照 DialogueGlyphs.Draw 写入临时 VRAM 区块并提交对应 SPRT/POLY_FT4 原语，然后 return false。
 * ============================================================================
 */
