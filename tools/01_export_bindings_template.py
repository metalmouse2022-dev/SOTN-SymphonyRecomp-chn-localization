#!/usr/bin/env python3
"""
01_export_bindings_template.py
从 SymphonyRecomp 的 assets/translation/translation_bindings.json 导出美版基准词条模板与统计信息。

用法:
    python tools/01_export_bindings_template.py \
        --bindings assets/translation/translation_bindings.json \
        --out-dir zh_kit/work
"""

import argparse
import json
from collections import Counter
from pathlib import Path


def decode_sotn_glyph8_preview(raw: bytes) -> str:
    """将美版 sotn-glyph-8 字节流粗略解码为可读参考文本（用于对照翻译）。"""
    # 美版小字表常见映射: 0x00=空格, 0x10-0x19=0-9, 0x21-0x3A=A-Z 等
    # 实际上原版包含混合 ASCII 与偏移字符，这里保留可打印 ASCII，其余用占位符显示
    out = []
    i = 0
    while i < len(raw):
        b = raw[i]
        if b == 0xFF:
            if i + 1 < len(raw) and raw[i + 1] == 0x00:
                break
            i += 2
            continue
        if b == 0x00:
            out.append(" ")
        elif 0x20 <= b <= 0x7E:
            out.append(chr(b))
        elif 0x10 <= b <= 0x19:
            out.append(str(b - 0x10))
        else:
            out.append(f"<{b:02X}>")
        i += 1
    return "".join(out).strip()


def decode_preview(raw: bytes, encoding: str) -> str:
    if encoding in ("ascii", "shift-jis"):
        trimmed = raw.rstrip(b"\x00")
        try:
            return trimmed.decode("cp932")
        except UnicodeDecodeError:
            return trimmed.decode("cp932", errors="replace")
    if encoding == "sotn-glyph-8":
        return decode_sotn_glyph8_preview(raw)
    if encoding == "sotn-menu-stat":
        stat_chars = "ＡＴＤＥＦ"
        chars = []
        for b in raw:
            if b == 0xFF:
                break
            chars.append(stat_chars[b] if b < len(stat_chars) else f"<{b:02X}>")
        return "".join(chars)
    return raw.hex()


def main() -> None:
    parser = argparse.ArgumentParser(description="导出 SymphonyRecomp 翻译词条模板")
    parser.add_argument(
        "--bindings",
        default="assets/translation/translation_bindings.json",
        help="translation_bindings.json 路径",
    )
    parser.add_argument(
        "--out-dir",
        default="zh_kit/work",
        help="输出目录",
    )
    args = parser.parse_args()

    bindings_path = Path(args.bindings)
    if not bindings_path.exists():
        raise FileNotFoundError(f"未找到绑定文件: {bindings_path}")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with bindings_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    strings = data.get("strings", {})
    scripts = data.get("scripts", {})

    enc_counter = Counter()
    ovl_counter = Counter()
    relocatable_count = 0
    fixed_slot_ids = []

    template_full = {}
    template_strings_only = {}

    for str_id, locs in strings.items():
        first = locs[0]
        raw = bytes.fromhex(first["originalHex"])
        enc = first["encoding"]
        preview = decode_preview(raw, enc)

        can_relocate = all(
            bool(loc.get("pointers")) or loc.get("reader") in ("menu", "message")
            for loc in locs
        )
        min_bytes = min(len(bytes.fromhex(loc["originalHex"])) for loc in locs)

        if can_relocate:
            relocatable_count += 1
        else:
            fixed_slot_ids.append(
                {
                    "id": str_id,
                    "encoding": enc,
                    "maxBytes": min_bytes,
                    "original": preview,
                }
            )

        for loc in locs:
            enc_counter[loc["encoding"]] += 1
            ovl_counter[loc["overlay"]] += 1

        template_full[str_id] = {
            "original": preview,
            "translation": "",
            "encoding": enc,
            "overlays": sorted({loc["overlay"] for loc in locs}),
            "canRelocate": can_relocate,
            "maxBytesIfFixed": None if can_relocate else min_bytes,
        }
        template_strings_only[str_id] = preview

    stats = {
        "totalStringIds": len(strings),
        "totalScripts": len(scripts),
        "scriptKeys": sorted(scripts.keys()),
        "encodings": dict(enc_counter),
        "relocatableStringIds": relocatable_count,
        "fixedSlotStringIds": len(fixed_slot_ids),
        "topOverlays": dict(ovl_counter.most_common(15)),
    }

    (out_dir / "strings_template_detailed.json").write_text(
        json.dumps(template_full, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "strings_en_reference.json").write_text(
        json.dumps(template_strings_only, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "fixed_slot_constraints.json").write_text(
        json.dumps(fixed_slot_ids, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "bindings_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"[OK] 已导出 {len(strings)} 条字符串 ID 与 {len(scripts)} 个脚本清单至 {out_dir}")
    print(f"     编码分布: {dict(enc_counter)}")
    print(f"     可重定位词条: {relocatable_count} | 固定字节槽位词条: {len(fixed_slot_ids)}")


if __name__ == "__main__":
    main()
