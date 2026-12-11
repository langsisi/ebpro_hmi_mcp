"""按偏移聚类列出数值输入控件（用于没有描述、只能按页面/位置定位的场景）。

同一窗口的控件在流里连续存放，窗口之间有明显间隔，因此按"相邻 0x1D 控件偏移间隔"
切段即可近似分出页面。每段给出：控件数、偏移范围、描述样例、标签样例、格式分布。

用法:
    python tools/cluster_numeric.py <工程> [间隔阈值KB] [--空描述]
"""

from __future__ import annotations

import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi import anchor, container  # noqa: E402

MAGIC = b"\xff\xfe\xff"


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    project = sys.argv[1]
    gap_kb = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 20
    only_empty = "--空描述" in sys.argv

    with open(project, "rb") as f:
        raw = f.read()
    stream, info = container.unpack(raw)

    parts = []
    pos = stream.find(MAGIC)
    while pos >= 0:
        if pos >= 1 and stream[pos - 1] == 0x1D:
            part = anchor._parse_part(stream, info, pos - 1)
            if part is not None:
                parts.append((pos - 1, part))
        pos = stream.find(MAGIC, pos + 1)
    parts.sort()
    total_empty = sum(1 for _, p in parts if not p.description)
    print(f"数值输入控件 0x1D 共 {len(parts)} 个，其中描述为空 {total_empty} 个")

    clusters: list[list[tuple[int, object]]] = []
    for item in parts:
        if clusters and item[0] - clusters[-1][-1][0] <= gap_kb * 1024:
            clusters[-1].append(item)
        else:
            clusters.append([item])

    print(f"按间隔>{gap_kb}KB 切分，得到 {len(clusters)} 段\n")
    for idx, cluster in enumerate(clusters):
        descs = [p.description for _, p in cluster if p.description]
        tags = []
        for _, p in cluster:
            for slot in p.slots:
                if slot.tag_name:
                    tags.append(slot.tag_name)
                elif slot.address_str and slot.address_str != "0":
                    tags.append(slot.address_str)
        fmts = collections.Counter(
            (p.type_params.get("int_digits"), p.type_params.get("frac_digits")) for _, p in cluster
        )
        empty = sum(1 for _, p in cluster if not p.description)
        if only_empty and empty == 0:
            continue
        print(f"段#{idx:<3} {len(cluster):>4} 个  0x{cluster[0][0]:08X}..0x{cluster[-1][0]:08X}  "
              f"空描述={empty}  格式={dict(fmts)}")
        for d in descs[:2]:
            print(f"        描述: {d!r}")
        for t in tags[:2]:
            print(f"        标签: {t!r}")
        if len(descs) > 2:
            print(f"        ... 另有 {len(descs) - 2} 个有描述控件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
