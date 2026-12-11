"""侦查：温度补偿类数值控件的偏移聚集情况 + 版本号字符串。"""

from __future__ import annotations

import collections
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi import anchor, container  # noqa: E402

MAGIC = b"\xff\xfe\xff"


def main() -> int:
    project = sys.argv[1]
    with open(project, "rb") as f:
        raw = f.read()
    stream, info = container.unpack(raw)

    groups: dict[str, list[int]] = collections.defaultdict(list)
    pos = stream.find(MAGIC)
    while pos >= 0:
        if pos >= 1 and stream[pos - 1] == 0x1D:
            part = anchor._parse_part(stream, info, pos - 1)
            if part is not None and ("温度补偿" in part.description or "值设定" in part.description):
                key = part.description
                for token in ("腔内控制温度补偿输入", "腔内巡检温度补偿输入", "控制温度补偿", "巡检温度补偿"):
                    if part.description.endswith(token):
                        key = token
                        break
                groups[key].append(pos - 1)
        pos = stream.find(MAGIC, pos + 1)

    print("描述尾缀 -> 数量 / 偏移范围 / 相邻间隔中位数")
    for key, offsets in sorted(groups.items(), key=lambda kv: min(kv[1])):
        offsets.sort()
        gaps = [b - a for a, b in zip(offsets, offsets[1:])]
        med = statistics.median(gaps) if gaps else 0
        print(f"  {key:<24} {len(offsets):>4} 个  0x{offsets[0]:08X}..0x{offsets[-1]:08X}  间隔中位数={med:.0f}")

    print("\n版本号字符串:")
    for needle in ("V1.0.0", "1.0.0"):
        for enc_name, enc in (("utf16", "utf-16-le"), ("ascii", "ascii")):
            data = needle.encode(enc)
            idx = stream.find(data)
            hits = 0
            while idx >= 0 and hits < 6:
                ctx = stream[max(0, idx - 6) : idx + 20]
                print(f"  {needle!r} {enc_name} @0x{idx:X}  {ctx.hex()}")
                idx = stream.find(data, idx + 1)
                hits += 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
