#!/usr/bin/env python3
"""
decompile_scripts.py
从 SymphonyRecomp 的 assets/translation/translation_bindings.json 反编译 21 个过场脚本
（dialogue / prologue / credits）为可编辑的 YAML 文本文件，便于翻译与校对。

用法:
    python tools/decompile_scripts.py \
        --bindings SymphonyRecomp/assets/translation/translation_bindings.json \
        --out-dir work/scripts_en
"""

import argparse
import json
import pathlib

DIALOGUE_CMDS = [
    ("END_CUTSCENE", []),
    ("LINE_BREAK", []),
    ("SET_SPEED", [1]),
    ("SET_WAIT", [1]),
    ("HIDE_DIALOG", []),
    ("SET_PORTRAIT", [1, 1]),
    ("NEXT_DIALOG", []),
    ("SET_POS", [1, 1]),
    ("CLOSE_DIALOG", []),
    ("PLAY_SOUND", [2]),
    ("WAIT_FOR_SOUND", []),
    ("SCRIPT_UNKNOWN_11", []),
    ("SET_EVENTS", [4]),
    ("SCRIPT_UNKNOWN_13", []),
    ("SCRIPT_SWITCH", [4, 4, 4]),
    ("SCRIPT_UNKNOWN_15", [4]),
    ("WAIT_FOR_FLAG", [1]),
    ("SET_FLAG", [1]),
    ("SCRIPT_UNKNOWN_18", []),
    ("LOAD_PORTRAIT", [4, 1]),
    ("SCRIPT_UNKNOWN_20", [2]),
    ("SCRIPT_UNKNOWN_21", []),
    ("RESET_FLAG", [1]),
    ("SCRIPT_UNKNOWN_23", []),
    ("WAIT_FOR_FLAG_RESET", [1]),
]

PROLOGUE_CMDS = [
    ("END", []),
    ("LINE_BREAK", [1]),
    ("PARAGRAPH_BREAK", [1]),
]

CREDITS_CMDS = [
    ("END_CREDITS", []),
    ("CREDITS_SUBTEXT", [1]),
    ("CREDITS_ENTRY", [1]),
    ("CREDITS_SECTION", [1]),
]


def decode_arg(raw: bytes, pos: int, size: int) -> int:
    if size == 1:
        return raw[pos]
    if size == 2:
        b0, b1 = raw[pos], raw[pos + 1]
        return ((b0 & 0xF0) << 4) | b1
    b0, b1, b2, b3 = raw[pos : pos + 4]
    return 0x80100000 | ((b0 & 0xF0) << 12) | (b1 << 8) | b3


def fmt_text(buf: bytes) -> str:
    out = []
    for b in buf:
        if b == 0x0A:
            out.append("\\n")
        elif b == 0x0D:
            out.append("\\r")
        elif b == 0x09:
            out.append("\\t")
        elif b == 0x22:
            out.append('\\"')
        elif b == 0x5C:
            out.append("\\\\")
        elif 0x20 <= b <= 0x7E:
            out.append(chr(b))
        else:
            out.append(f"\\x{b:02X}")
    return '"' + "".join(out) + '"'


def decompile_script(raw: bytes, kind: str, base_addr: int, events_addr: int | None) -> list[str]:
    cmds = (
        DIALOGUE_CMDS
        if kind == "dialogue"
        else PROLOGUE_CMDS
        if kind == "prologue"
        else CREDITS_CMDS
    )
    rows: list[str] = []
    i = 0
    limit = len(raw)
    if events_addr is not None and events_addr > base_addr:
        limit = min(limit, events_addr - base_addr)

    while i < limit:
        b = raw[i]
        if b >= 0x20:
            j = i
            while j < limit and raw[j] >= 0x20:
                j += 1
            rows.append(f"  - [TEXT, {fmt_text(raw[i:j])}]")
            i = j
            continue
        if b >= len(cmds):
            rows.append(f"  - [BYTE, 0x{b:02X}]")
            i += 1
            continue
        name, sizes = cmds[b]
        i += 1
        if kind == "dialogue" and name == "SCRIPT_SWITCH":
            args = []
            args.append(f"0x{decode_arg(raw, i, 4):08X}")
            i += 4
            while i + 4 <= limit and raw[i] >= 0x80:
                args.append(f"0x{decode_arg(raw, i, 4):08X}")
                i += 4
            rows.append(f"  - [{name}, {', '.join(args)}]")
            continue
        args = []
        for sz in sizes:
            if i + sz > limit:
                break
            val = decode_arg(raw, i, sz)
            i += sz
            if sz == 4:
                args.append(f"0x{val:08X}")
            elif sz == 2:
                args.append(f"0x{val:03X}")
            else:
                args.append(str(val))
        if args:
            rows.append(f"  - [{name}, {', '.join(args)}]")
        else:
            rows.append(f"  - [{name}]")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="反编译 SymphonyRecomp 过场脚本为 YAML")
    parser.add_argument(
        "--bindings",
        default="assets/translation/translation_bindings.json",
        help="translation_bindings.json 路径",
    )
    parser.add_argument(
        "--out-dir",
        default="work/scripts_en",
        help="输出 YAML 目录",
    )
    args = parser.parse_args()

    bindings_path = pathlib.Path(args.bindings)
    if not bindings_path.exists():
        raise FileNotFoundError(f"未找到绑定文件: {bindings_path}")

    tb = json.loads(bindings_path.read_text(encoding="utf-8"))
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    events = tb.get("events", {})
    total_text_rows = 0
    for key, info in tb["scripts"].items():
        ov, name = key.split(":", 1)
        raw = bytes.fromhex(info["originalHex"])
        base = info["base"]
        offset = int(info["offset"], 16)
        addr = base + offset
        ev_addr = None
        if ov in events:
            ev_addr = int(events[ov], 16)
        rows = decompile_script(raw, info["kind"], addr, ev_addr)
        total_text_rows += sum(1 for r in rows if r.startswith("  - [TEXT,"))
        yaml_path = out_dir / f"{ov}_{name}.yaml"
        yaml_path.write_text("script:\n" + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"Decompiled {len(tb['scripts'])} scripts, total TEXT rows={total_text_rows} -> {out_dir}")


if __name__ == "__main__":
    main()
