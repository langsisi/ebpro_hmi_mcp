"""侦查：列出所有数值输入控件(0x1D)的描述分布，并搜索版本号字符串位置。"""

from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi import anchor, container  # noqa: E402

MAGIC = b"\xff\xfe\xff"


def main() -> int:
    project = sys.argv[1]
    keyword = sys.argv[2] if len(sys.argv) > 2 else "温度补偿"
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

    print(f"数值输入控件(0x1D) 总数: {len(parts)}")
    hit = [(o, p) for o, p in parts if keyword in p.description]
    print(f"描述含 {keyword!r}: {len(hit)}")

    def norm(desc: str) -> str:
        return re.sub(r"\d+", "#", desc)

    print("\n描述模板分布:")
    for name, count in collections.Counter(norm(p.description) for _, p in parts).most_common(30):
        print(f"  {count:4d}  {name}")

    print("\n按格式分组:")
    for key, count in collections.Counter(
        (p.type_params.get("int_digits"), p.type_params.get("frac_digits"), p.part_type) for _, p in parts
    ).most_common():
        print(f"  {count:4d}  {key}")

    print("\n版本号字符串:")
    for needle in ("V1.0.0", "v1.0.0", "1.0.0"):
        for enc_name, enc in (("utf16", "utf-16-le"), ("ascii", "ascii")):
            data = needle.encode(enc)
            idx = stream.find(data)
            while idx >= 0:
                ctx = stream[max(0, idx - 8) : idx + 24]
                print(f"  {needle!r} {enc_name} @0x{idx:X}  {ctx.hex()}")
                idx = stream.find(data, idx + 1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
