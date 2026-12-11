"""统计：按描述子串列出数值控件的当前格式（小数点位数/上下限）。

用法:
    python tools/digits_report.py <工程> [描述子串]
"""

from __future__ import annotations

import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi.document import Document  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    path = sys.argv[1]
    keyword = sys.argv[2] if len(sys.argv) > 2 else "腔内控制温度补偿输入"
    doc = Document.load(path)
    hits = doc.locate(description=keyword)
    print(f"描述包含 {keyword!r} 的控件: {len(hits)} 个")
    if not hits:
        return 1

    print("\n按格式分组（int_digits, frac_digits, device_frac, data_format）:")
    groups = collections.Counter(
        (w.int_digits, w.frac_digits, w.fields["device_frac_digits"].value, w.data_format) for w in hits
    )
    for key, count in groups.most_common():
        print(f"  {count:4d} 个  {key}")

    print("\n按描述前缀分组:")
    prefixes = collections.Counter(w.description.split("层")[0] + "层" for w in hits)
    for key, count in prefixes.most_common(20):
        print(f"  {count:4d} 个  {key}")

    print("\n前 15 个控件:")
    for w in hits[:15]:
        print(f"  {w.description!r}  int={w.int_digits} frac={w.frac_digits} "
              f"dev_frac={w.fields['device_frac_digits'].value} fmt={w.data_format} "
              f"limits={w.limits}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
