"""按描述关键字批量改字段。

用法:
    python tools/batch_set.py <工程> <输出> --描述 "关键字1,关键字2" --字段 "int_digits=2,frac_digits=2"
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi.document import Document  # noqa: E402


def parse_args(argv: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--"):
            out[argv[i][2:]] = argv[i + 1] if i + 1 < len(argv) else ""
            i += 2
        else:
            i += 1
    return out


def main() -> int:
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    project, out_path = sys.argv[1], sys.argv[2]
    opts = parse_args(sys.argv[3:])
    keywords = [k.strip() for k in (opts.get("描述") or "").split(",") if k.strip()]
    fields: list[tuple[str, object]] = []
    for item in (opts.get("字段") or "").split(","):
        if not item.strip():
            continue
        name, _, raw = item.partition("=")
        value: object = int(raw) if raw.strip().lstrip("-").isdigit() else raw.strip()
        fields.append((name.strip(), value))
    if not keywords or not fields:
        print("需要 --描述 和 --字段")
        return 2

    doc = Document.load(project)
    targets: dict[int, object] = {}
    for kw in keywords:
        hits = doc.locate(description=kw)
        print(f"  {kw!r}: {len(hits)} 个")
        for w in hits:
            targets[w.offset] = w
    if not targets:
        print("没有命中控件")
        return 1

    for w in targets.values():
        for name, value in fields:
            doc.set(w, name, value)
    print(f"共 {len(targets)} 个控件 × {len(fields)} 个字段")
    print("保存:", doc.save(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
