"""列出所有窗口（按窗口记录签名识别），并统计区间内的数值输入/显示控件。

窗口记录布局: u32 present | CStringW title | u32 w | u32 h | 5×u16 | u32 layer_count | 图层...
相邻两个窗口标题之间的区间就是该窗口的对象区。

用法:
    python tools/list_windows.py <工程> [只显示关键字]
"""

from __future__ import annotations

import collections
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi import anchor, container  # noqa: E402

MAGIC = b"\xff\xfe\xff"


def find_windows(stream: bytes) -> list[tuple[int, str]]:
    found: dict[int, str] = {}
    pos = stream.find(MAGIC)
    while pos >= 0:
        if pos >= 4:
            data_start = pos + 4
            count = stream[pos + 3]
            present = struct.unpack_from("<I", stream, pos - 4)[0]
            if present in (0, 1) and 0 < count < 0xFF and data_start + count * 2 + 22 <= len(stream):
                tail = stream[data_start + count * 2 : data_start + count * 2 + 22]
                w, h = struct.unpack_from("<II", tail, 0)
                layers = struct.unpack_from("<I", tail, 18)[0]
                if 0 < w <= 4096 and 0 < h <= 4096 and 0 < layers < 64:
                    title = stream[data_start : data_start + count * 2].decode("utf-16-le", errors="ignore")
                    found[data_start] = title
        pos = stream.find(MAGIC, pos + 1)
    return sorted(found.items())


def numeric_parts(stream: bytes, info, start: int, end: int) -> list[tuple[int, object]]:
    out = []
    pos = stream.find(MAGIC, start)
    while 0 <= pos < end:
        if pos >= 1 and stream[pos - 1] in (0x1D, 0x1E):
            part = anchor._parse_part(stream, info, pos - 1)
            if part is not None:
                out.append((pos - 1, part))
        pos = stream.find(MAGIC, pos + 1)
    return out


def main() -> int:
    project = sys.argv[1]
    keyword = sys.argv[2] if len(sys.argv) > 2 else ""
    with open(project, "rb") as f:
        raw = f.read()
    stream, info = container.unpack(raw)

    windows = find_windows(stream)
    print(f"识别到窗口 {len(windows)} 个\n")
    for idx, (pos, title) in enumerate(windows):
        end = windows[idx + 1][0] if idx + 1 < len(windows) else len(stream)
        if keyword and keyword not in title:
            continue
        parts = numeric_parts(stream, info, pos, end)
        if not parts and not keyword:
            continue
        kinds = collections.Counter(p.part_type for _, p in parts)
        fmts = collections.Counter(
            (p.type_params.get("int_digits"), p.type_params.get("frac_digits")) for _, p in parts
        )
        empty = sum(1 for _, p in parts if not p.description)
        print(f"0x{pos:08X}  {title!r:<28} 区间 {(end - pos) // 1024}KB  "
              f"0x1D={kinds.get(0x1D, 0)} 0x1E={kinds.get(0x1E, 0)} 空描述={empty}")
        if parts:
            descs = [p.description or "<空>" for _, p in parts][:3]
            print(f"          描述样例: {descs}   格式: {dict(fmts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
