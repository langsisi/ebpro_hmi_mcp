"""通用改字段：按描述定位控件 → 改任意字段 → 保存并自校验。

用法:
    python tools/set_field.py <工程> <描述> <字段名> <新值> <输出文件>

示例:
    python tools/set_field.py 工程.cmtp "A腔3层1区腔内控制温度补偿输入" slot0.address "VAR://AOvenRetain.iOvenTempOffset_Ctrl[2,1]" out/new.cmtp
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi.document import Document  # noqa: E402


def main() -> int:
    if len(sys.argv) < 6:
        print(__doc__)
        return 2
    project, description, field_name, value, out_path = sys.argv[1:6]
    doc = Document.load(project)
    hits = doc.locate(description=description)
    if not hits:
        print(f"找不到描述包含 {description!r} 的控件")
        return 1
    if len(hits) > 1:
        print(f"命中 {len(hits)} 个控件，用第 1 个: {hits[0].description!r}")

    widget = hits[0]
    old = widget.fields[field_name].value
    if field_name == "limits":
        doc.set_limits(widget, [float(x) for x in value.split(",")])
    else:
        doc.set(widget, field_name, value)
    print(f"{widget.description!r} @0x{widget.offset:X}  {field_name}: {old!r} -> {value!r}")

    result = doc.save(out_path)
    print("保存:", result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
