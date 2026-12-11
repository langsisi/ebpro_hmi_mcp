"""探测窗口记录签名：窗口标题前后是否有 (present, w, h, 5×u16, layer_count) 结构。

若可识别，则 [窗口起点, 下一窗口起点) 就是该页的对象区间，可在其中精确取控件。
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi import container  # noqa: E402

TITLES = [
    "工艺按钮底层",
    "A腔温度修正_1",
    "烤箱固定温度补偿值",
    "A腔参数设置",
    "烤箱固定温度补偿值2",
]


def main() -> int:
    project = sys.argv[1]
    with open(project, "rb") as f:
        raw = f.read()
    stream, info = container.unpack(raw)

    for title in TITLES:
        data = title.encode("utf-16-le")
        pos = stream.find(data)
        if pos < 0:
            print(f"{title!r}: 未找到")
            continue
        while pos >= 0:
            if pos >= 8:
                present = struct.unpack_from("<I", stream, pos - 8)[0]
                count_byte = stream[pos - 1]
                magic_ok = stream[pos - 4 : pos - 1] == b"\xff\xfe\xff"
                tail = stream[pos + len(data) : pos + len(data) + 22]
                if len(tail) == 22:
                    w, h = struct.unpack_from("<II", tail, 0)
                    five = struct.unpack_from("<5H", tail, 8)
                    layers = struct.unpack_from("<I", tail, 18)[0]
                    if (
                        magic_ok
                        and present in (0, 1)
                        and count_byte == len(title)
                        and 0 < w <= 4096
                        and 0 < h <= 4096
                        and layers < 64
                    ):
                        print(f"{title!r} @0x{pos:08X} present={present} count={count_byte} "
                              f"w={w} h={h} five={five} layer_count={layers}")
            pos = stream.find(data, pos + 1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
