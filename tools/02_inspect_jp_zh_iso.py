#!/usr/bin/env python3
"""
02_inspect_jp_zh_iso.py
解析 PS1 日版汉化镜像（支持 Mode2/2352 .bin 与 2048 .iso），
列出 ISO9660 文件树、提取关键二进制文件（如 DRA.BIN / F_TITLE.BIN），并扫描候选中文文本。

用法:
    python tools/02_inspect_jp_zh_iso.py path/to/sotn_jp_zh.bin --out-dir zh_kit/work/jp_zh_dump
"""

import argparse
import re
import struct
from pathlib import Path


class Ps1IsoReader:
    def __init__(self, path: Path):
        self.path = path
        self.fh = path.open("rb")
        self.sector_size, self.data_offset = self._detect_format()

    def _detect_format(self) -> tuple[int, int]:
        # 检查 LBA 16 的 ISO9660 Primary Volume Descriptor 签名 "\x01CD001"
        for sector_size, data_offset in ((2352, 24), (2048, 0), (2352, 16)):
            self.fh.seek(16 * sector_size + data_offset)
            sig = self.fh.read(6)
            if sig == b"\x01CD001":
                return sector_size, data_offset
        raise ValueError("无法识别 ISO9660 卷描述符，请确认输入是有效的 PS1 Track 1 .bin 或 .iso 镜像。")

    def read_sectors(self, lba: int, size: int) -> bytes:
        out = bytearray()
        remaining = size
        cur_lba = lba
        while remaining > 0:
            self.fh.seek(cur_lba * self.sector_size + self.data_offset)
            chunk = self.fh.read(min(2048, remaining))
            if not chunk:
                break
            out.extend(chunk)
            remaining -= len(chunk)
            cur_lba += 1
        return bytes(out)

    def list_files(self) -> list[tuple[str, int, int]]:
        pvd = self.read_sectors(16, 2048)
        root_rec = pvd[156:190]
        root_lba = struct.unpack_from("<I", root_rec, 2)[0]
        root_size = struct.unpack_from("<I", root_rec, 10)[0]
        files: list[tuple[str, int, int]] = []
        self._walk_dir("", root_lba, root_size, files)
        return files

    def _walk_dir(self, prefix: str, lba: int, size: int, out: list[tuple[str, int, int]]) -> None:
        data = self.read_sectors(lba, size)
        pos = 0
        while pos < len(data):
            rec_len = data[pos]
            if rec_len == 0:
                # 跳到下一个 2048 扇区边界
                pos = ((pos // 2048) + 1) * 2048
                continue
            rec = data[pos : pos + rec_len]
            pos += rec_len
            if len(rec) < 34:
                continue
            ext_lba = struct.unpack_from("<I", rec, 2)[0]
            ext_size = struct.unpack_from("<I", rec, 10)[0]
            flags = rec[25]
            name_len = rec[32]
            raw_name = rec[33 : 33 + name_len]
            if raw_name in (b"\x00", b"\x01"):
                continue
            name = raw_name.decode("ascii", errors="ignore").split(";")[0]
            full = f"{prefix}/{name}" if prefix else name
            if flags & 0x02:
                self._walk_dir(full, ext_lba, ext_size, out)
            else:
                out.append((full, ext_lba, ext_size))

    def close(self) -> None:
        self.fh.close()


CJK_RE = re.compile(r"[\u4e00-\u9fff]{2,}")


def scan_strings(blob: bytes, encoding: str, min_cjk: int = 2) -> list[tuple[int, str]]:
    """按空字节分割扫描候选中文文本片段。"""
    results: list[tuple[int, str]] = []
    offset = 0
    for part in blob.split(b"\x00"):
        if len(part) >= 4:
            try:
                text = part.decode(encoding)
                if CJK_RE.search(text) and sum(ord(c) < 0x20 and c not in "\r\n\t" for c in text) == 0:
                    results.append((offset, text.strip()))
            except UnicodeDecodeError:
                pass
        offset += len(part) + 1
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="检查 PS1 日版汉化镜像并提取候选中文文本")
    parser.add_argument("iso_path", help="PS1 镜像路径 (.bin 或 .iso)")
    parser.add_argument("--out-dir", default="zh_kit/work/jp_zh_dump", help="输出目录")
    parser.add_argument(
        "--encoding",
        default="gbk",
        choices=("gbk", "gb18030", "big5", "cp932"),
        help="扫描文本使用的字符编码（默认 gbk）",
    )
    parser.add_argument(
        "--extract-core",
        action="store_true",
        help="同时提取 DRA.BIN、F_TITLE.BIN 等核心文件到 extracted/",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    reader = Ps1IsoReader(Path(args.iso_path))
    try:
        print(f"[INFO] 镜像格式: sector={reader.sector_size}, data_offset={reader.data_offset}")
        files = reader.list_files()
        print(f"[INFO] 共发现 {len(files)} 个 ISO9660 文件")

        (out_dir / "iso_file_list.txt").write_text(
            "\n".join(f"{path}\tLBA={lba}\tSIZE={size}" for path, lba, size in files),
            encoding="utf-8",
        )

        # 重点扫描 DRA.BIN、BIN/F_TITLE.BIN、ST/SEL 等核心文本区
        targets = [
            f
            for f in files
            if f[0].upper().endswith(("DRA.BIN", "F_TITLE.BIN", "SEL.BIN", "ST0.BIN", "LIB.BIN", "NO3.BIN", "CEN.BIN"))
            or f[0].upper().startswith("SLPM_")
        ]
        print(f"[INFO] 命中 {len(targets)} 个核心文本目标文件，开始按 {args.encoding} 扫描...")

        dump_lines = []
        for path, lba, size in targets:
            blob = reader.read_sectors(lba, size)
            if args.extract_core:
                dest = out_dir / "extracted" / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(blob)

            hits = scan_strings(blob, args.encoding)
            dump_lines.append(f"===== {path} (size={size}, hits={len(hits)}) =====")
            for off, text in hits[:500]:
                dump_lines.append(f"0x{off:06X}: {text}")

        cand_file = out_dir / f"jp_zh_candidates_{args.encoding}.txt"
        cand_file.write_text("\n".join(dump_lines), encoding="utf-8")
        print(f"[OK] 文件列表与候选中文文本已保存至: {out_dir}")
        print("     提示: 若命中极少，说明该汉化镜像采用了自定义 Shift-JIS 重映射字库，")
        print("     请参考 docs/TECHNICAL_GUIDE.md使用 --extract-core 后做码表对照。")
    finally:
        reader.close()


if __name__ == "__main__":
    main()
