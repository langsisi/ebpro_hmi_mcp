"""批量改数值控件的小数点位数。

用法:
    python tools/batch_digits.py <工程> <描述子串> <A腔/B腔...> <以上位数> <以下位数> <输出>
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi.document import Document  # noqa: E402


def main() -> int:
    if len(sys.argv) < 7:
        print(__doc__)
        return 2
    project, keyword, prefix, int_digits, frac_digits, out_path = sys.argv[1:7]
    doc = Document.load(project)
    hits = [w for w in doc.locate(description=keyword) if w.description.startswith(prefix)]
    if not hits:
        print(f"没有描述以 {prefix!r} 开头且包含 {keyword!r} 的控件")
        return 1
    for w in hits:
        doc.set(w, "int_digits", int(int_digits))
        doc.set(w, "frac_digits", int(frac_digits))
        print(f"  {w.description!r}: int={w.int_digits} frac={w.frac_digits} -> {int_digits}.{frac_digits}")
    print(f"\n共 {len(hits)} 个控件，保存:", doc.save(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
