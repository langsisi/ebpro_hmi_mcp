"""按窗口标题（页面）批量改控件字段——适用于控件没有描述的场景。

用法:
    python tools/window_set.py <工程> <输出> --窗口 "A腔温度修正_1" --字段 "int_digits=2,frac_digits=2" [--类型 1D]

--类型: 1D=数值输入, 1E=数值显示, 逗号分隔, 缺省=全部可识别控件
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
    title = opts.get("窗口") or ""
    if not title:
        print("需要 --窗口")
        return 2

    types: tuple[int, ...] | None = None
    raw_types = opts.get("类型")
    if raw_types:
        types = tuple(int(x.strip(), 16) for x in raw_types.split(",") if x.strip())

    fields: list[tuple[str, object]] = []
    for item in (opts.get("字段") or "").split(","):
        if not item.strip():
            continue
        name, _, raw = item.partition("=")
        value: object = int(raw) if raw.strip().lstrip("-").isdigit() else raw.strip()
        fields.append((name.strip(), value))
    if not fields and not opts.get("宽度"):
        print("需要 --字段 或 --宽度")
        return 2

    doc = Document.load(project)
    titles = [t.strip() for t in title.replace("，", ",").split(",") if t.strip()]
    widgets = []
    for name in titles:
        found = doc.locate_window(name, part_types=types)
        print(f"窗口 {name!r} 内控件 {len(found)} 个")
        widgets.extend(found)
    print(f"合计 {len(widgets)} 个")
    if not widgets:
        return 1

    field_map = dict(fields)
    int_d = field_map.get("int_digits")
    frac_d = field_map.get("frac_digits")

    # --筛选 "3,1"：只改当前位数为 (3,1) 的控件，其余保持原样
    only_digits: tuple[int, int] | None = None
    raw_filter = opts.get("筛选")
    if raw_filter:
        parts = [x.strip() for x in raw_filter.split(",")]
        only_digits = (int(parts[0]), int(parts[1]))
        print(f"只处理当前位数为 {only_digits} 的控件")

    # --宽度 54：保持控件中心不变，把宽度调整为指定值（左右对称扩展/收缩）
    target_width = opts.get("宽度")
    if target_width:
        print(f"同时把宽度统一为 {target_width}")

    changed = 0
    for w in widgets:
        if only_digits is not None and (w.int_digits, w.frac_digits) != only_digits:
            continue
        changed += 1
        for name, value in fields:
            # 控件没有该字段时跳过（同页可能有不同类型的控件）
            if name not in w.fields:
                continue
            doc.set(w, name, value)
        if int_d is not None and frac_d is not None:
            target = "#" * int(int_d) + "." + "#" * int(frac_d)
            for key in [k for k in w.fields if k.startswith("placeholder")]:
                doc.set(w, key, target)
        print(f"  {w.description or '<无描述>':<30} 0x{w.offset:08X}  {w.type_name}")
        if target_width and "rect.left" in w.fields and "rect.right" in w.fields:
            left = w.fields["rect.left"].value
            right = w.fields["rect.right"].value
            width = int(target_width)
            new_left = (left + right) // 2 - width // 2
            doc.set(w, "rect.left", new_left)
            doc.set(w, "rect.right", new_left + width)
            # 文本起点必须跟随新的左边界，否则文本区被挤窄、右侧字符会被裁掉
            if "placeholder0.lx" in w.fields:
                doc.set(w, "placeholder0.lx", new_left)
    print(f"实际修改 {changed} 个控件")
    print("保存:", doc.save(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
