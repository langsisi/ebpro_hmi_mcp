"""自检：按描述定位控件并打印字段；可选改写后保存到新文件。

用法:
    python tools/probe_pages.py <工程> --描述 "A腔3层1区腔内控制温度补偿输入"
    python tools/probe_pages.py <工程> --描述 "..." --新标签 "VAR:/xxx" --上下限 0,1000,0,1000 --输出 out.cmtp
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi.document import Document  # noqa: E402


def parse_args(argv: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--"):
            key = argv[i][2:]
            out[key] = argv[i + 1] if i + 1 < len(argv) else ""
            i += 2
        else:
            i += 1
    return out


def dump(widget) -> None:
    print(f"  @0x{widget.offset:X} 0x{widget.part_type:02X} {widget.type_name}")
    print(f"    描述 = {widget.description!r}")
    for i, slot in enumerate(widget.slots):
        if slot.device_name or slot.address_str or slot.tag_name:
            print(f"    槽{i}: 设备={slot.device_name!r} 地址={slot.address_str!r} "
                  f"标签={slot.tag_name!r} tag_type={slot.tag_type} 宽度={slot.data_width}")
    if widget.limits is not None:
        print(f"    上下限(设备下限,设备上限,输入下限,输入上限) = {widget.limits}")
        print(f"    格式: data_format={widget.data_format} int={widget.int_digits} frac={widget.frac_digits}")
    print(f"    可改字段: {sorted(widget.fields)}")


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    path = sys.argv[1]
    opts = parse_args(sys.argv[2:])

    t0 = time.time()
    doc = Document.load(path)
    print(f"容器 format=0x{doc.info.format:X} archive=0x{doc.info.archive_version:X} 长度={len(doc.raw)}")

    desc = opts.get("描述") or opts.get("description")
    tag = opts.get("标签") or opts.get("tag")
    hits = doc.locate(description=desc, tag=tag)
    print(f"命中 {len(hits)} 个控件（耗时 {time.time() - t0:.2f}s）")
    if not hits:
        return 1
    for w in hits:
        dump(w)

    if opts.get("输出"):
        target = hits[0]
        if opts.get("新标签"):
            doc.set_tag(target, 3, opts["新标签"])
        if opts.get("上下限"):
            doc.set_limits(target, [float(x) for x in opts["上下限"].split(",")])
        if opts.get("新描述"):
            doc.set_description(target, opts["新描述"])
        if doc.edits:
            print("\n保存结果:", doc.save(opts["输出"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
