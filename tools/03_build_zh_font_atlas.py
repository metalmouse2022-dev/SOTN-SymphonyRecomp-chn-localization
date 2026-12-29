#!/usr/bin/env python3
"""
03_build_zh_font_atlas.py
根据中文 strings.json 与可选的 scripts/*.yaml 自动生成符合 SymphonyRecomp 规范的：
  - translations/zh-CN/fonts/bios-fallback/atlas.png + manifest.json
    (同时兼容 FontPack.Load 的 16x15 BIOS 点阵与 DialogueFont.Load 的 type="utf8" 对话字体!)
  - translations/zh-CN/fonts/zh_charmap.json (UTF-8 汉字 -> 虚拟 16-bit 码点与索引映射)
  - translations/zh-CN/manifest.json

依赖: pip install pillow

用法:
    python tools/03_build_zh_font_atlas.py \
        --font RecompOne/RecompOne.UI/Assets/NotoSansCJK-Regular.otf \
        --strings zh_kit/work/strings_zh_cn.json \
        --pack-dir translations/zh-CN
"""

import argparse
import json
import math
import shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def collect_unique_chars(strings_path: Path, scripts_dir: Path | None) -> list[str]:
    chars: set[str] = set()
    if strings_path.exists():
        data = json.loads(strings_path.read_text(encoding="utf-8"))
        for val in data.values():
            if isinstance(val, str):
                for ch in val:
                    if ord(ch) >= 0x80:
                        chars.add(ch)

    if scripts_dir and scripts_dir.exists():
        for yaml_file in scripts_dir.glob("*.yaml"):
            text = yaml_file.read_text(encoding="utf-8", errors="ignore")
            for ch in text:
                if ord(ch) >= 0x80:
                    chars.add(ch)

    # 始终保留常用中文标点与版权符号，避免遗漏
    for ch in "，。！？：；“”‘’（）【】《》、—…·～％＋－×÷":
        chars.add(ch)

    return sorted(chars, key=ord)


def alloc_virtual_codes(count: int) -> list[int]:
    """
    分配避开 0x00 低字节与标准 ASCII 的虚拟 16-bit 码点（用于 Krom2RawAdd / bios-fallback）。
    范围: high in 0xE0..0xFC, low in 0x40..0xFC (排除 0x7F)，可容纳 29 * 188 = 5,452 字。
    """
    codes: list[int] = []
    for hi in range(0xE0, 0xFD):
        for lo in range(0x40, 0xFD):
            if lo == 0x7F:
                continue
            codes.append((hi << 8) | lo)
            if len(codes) >= count:
                return codes
    raise OverflowError(f"唯一非 ASCII 字符数 ({count}) 超过虚拟码点容量 ({len(codes)})")


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 SymphonyRecomp 简体中文点阵图集与语言包清单")
    parser.add_argument("--font", required=True, help="TTF/OTF 中文字体路径（推荐像素字体或 NotoSansCJK）")
    parser.add_argument("--strings", required=True, help="已翻译的 strings.json 路径")
    parser.add_argument("--scripts-dir", default="", help="可选的过场脚本目录 (含 *.yaml)")
    parser.add_argument("--pack-dir", default="translations/zh-CN", help="输出语言包目录")
    parser.add_argument("--font-size", type=int, default=14, help="字号（默认 14px，适配 16x15 格）")
    parser.add_argument("--threshold", type=int, default=110, help="单色/高对比光栅化亮度参考阈值")
    parser.add_argument("--bindings", default="", help="可选 translation_bindings.json 路径（用于生成 scripts 所需的 overlays 区域表）")
    args = parser.parse_args()

    strings_path = Path(args.strings)
    scripts_dir = Path(args.scripts_dir) if args.scripts_dir else None
    pack_dir = Path(args.pack_dir)
    fb_dir = pack_dir / "fonts" / "bios-fallback"
    fb_dir.mkdir(parents=True, exist_ok=True)

    chars = collect_unique_chars(strings_path, scripts_dir)
    codes = alloc_virtual_codes(len(chars))
    print(f"[INFO] 收集到 {len(chars)} 个唯一非 ASCII 字符，开始光栅化 16x15 图集...")

    cell_w, cell_h = 16, 15
    cols = 64
    rows = max(1, math.ceil(len(chars) / cols))
    atlas = Image.new("RGBA", (cols * cell_w, rows * cell_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(atlas)
    font = ImageFont.truetype(args.font, args.font_size)

    glyphs_manifest = []
    charmap = {}

    for idx, (ch, code) in enumerate(zip(chars, codes)):
        gx = (idx % cols) * cell_w
        gy = (idx // cols) * cell_h

        # 在单字小画布绘制
        cell = Image.new("L", (cell_w, cell_h), 0)
        cdraw = ImageDraw.Draw(cell)
        if args.font_size <= 12:
            cdraw.fontmode = "1"
            cdraw.text((2, 1), ch, fill=255, font=font)
        else:
            bbox = cdraw.textbbox((0, 0), ch, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            ox = max(0, (cell_w - tw) // 2 - bbox[0])
            oy = max(0, (cell_h - th) // 2 - bbox[1])
            cdraw.text((ox, oy), ch, fill=255, font=font)

        # 写入 RGBA 图集（同时满足 FontBitmap.Monochrome 与 DialogueFont）
        for y in range(cell_h):
            for x in range(cell_w):
                lum = cell.getpixel((x, y))
                if lum >= args.threshold:
                    atlas.putpixel((gx + x, gy + y), (255, 255, 255, 255))
                elif lum >= 48 and args.font_size > 12:
                    # 保留轻微抗锯齿供 DialogueFont 采样，Monochrome 仍只认高亮度像素
                    atlas.putpixel((gx + x, gy + y), (lum, lum, lum, lum))

        glyphs_manifest.append(
            {
                "code": code,
                "character": ch,
                "rect": [gx, gy, cell_w, cell_h],
                "renderSize": [12, 12],
                "advance": 12,
                "offset": [0, 0],
            }
        )
        charmap[ch] = {
            "kromCode": code,
            "kromHex": f"{code:04X}",
            "glyphIndex": idx,
        }

    atlas.save(fb_dir / "atlas.png")

    fb_manifest = {
        "type": "utf8",
        "image": "atlas.png",
        "sampling": "pixel-crop" if args.font_size <= 12 else "default",
        "glyphSize": [16, 15],
        "renderSize": [12, 12],
        "glyphs": glyphs_manifest,
    }
    (fb_dir / "manifest.json").write_text(
        json.dumps(fb_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (pack_dir / "fonts" / "zh_charmap.json").write_text(
        json.dumps(charmap, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 复制 strings.json 到语言包目录
    target_strings = pack_dir / "strings.json"
    if strings_path.resolve() != target_strings.resolve():
        shutil.copy2(strings_path, target_strings)

    # 生成顶层 manifest.json
    pack_manifest = {
        "language": "简体中文 (zh-CN)",
        "strings": "strings.json",
        "dialogue": {
            "visibleLines": 4,
            "textLeft": 12,
            "textWidth": 192,
            "textTop": 16,
            "textHeight": 48,
        },
        "fonts": {
            "bios-fallback": {
                "manifest": "fonts/bios-fallback/manifest.json"
            }
        },
    }
    if args.bindings and Path(args.bindings).exists():
        tb = json.loads(Path(args.bindings).read_text(encoding="utf-8"))
        overlays_map = {}
        for sinfo in tb.get("scripts", {}).values():
            ov = sinfo["overlay"]
            end_off = int(sinfo["offset"], 16) + len(sinfo["originalHex"]) // 2 + 0x1000
            prev = overlays_map.get(ov)
            if prev is None or end_off > prev["end"]:
                overlays_map[ov] = {
                    "base": sinfo["base"],
                    "loadOffset": sinfo["loadOffset"],
                    "end": end_off,
                }
        pack_manifest["overlays"] = overlays_map
    if scripts_dir and scripts_dir.exists():
        target_scripts = pack_dir / "scripts"
        if scripts_dir.resolve() != target_scripts.resolve():
            shutil.copytree(scripts_dir, target_scripts, dirs_exist_ok=True)
        pack_manifest["scripts"] = "scripts"

    (pack_dir / "manifest.json").write_text(
        json.dumps(pack_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[OK] 语言包已生成至 {pack_dir}（图集尺寸 {atlas.size[0]}x{atlas.size[1]}，共 {len(chars)} 字）")


if __name__ == "__main__":
    main()
