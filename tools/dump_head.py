"""诊断：打印窗口表前几个窗口的头部与首个控件的原始字节。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi import container, sections  # noqa: E402
from ebpro_hmi.carchive import Reader  # noqa: E402


def hexdump(data: bytes, base: int, width: int = 16) -> None:
    for off in range(0, len(data), width):
        chunk = data[off : off + width]
        hexs = " ".join(f"{b:02X}" for b in chunk)
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        print(f"  {base + off:08X}  {hexs:<{width * 3}}  {text}")


def main() -> int:
    path = sys.argv[1]
    max_windows = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    with open(path, "rb") as f:
        raw = f.read()
    stream, info = container.unpack(raw)
    ar = Reader(stream, archive_version=info.archive_version)
    ar.is_cmt_model = True

    win_slots, model_id, res = sections._read_sections_1_to_5(ar)
    print(f"win_slots={win_slots} model_id={model_id} res={res} pos=0x{ar.pos:X}")
    sections._read_raw_image_store(ar)
    print(f"sec6 之后 0x{ar.pos:X}")
    id_to_type: dict[int, str] = {}
    sections._read_pic_group_library(ar, id_to_type)
    print(f"sec7-1 之后 0x{ar.pos:X}")
    sections._read_pic_group_library(ar, id_to_type)
    print(f"sec7-2 之后 0x{ar.pos:X}")
    sections._read_sound_library(ar)
    print(f"sec8 之后 0x{ar.pos:X}")

    for slot in range(max_windows):
        start = ar.pos
        present = ar.read_u32()
        title = ar.read_cstring()
        w = ar.read_u32()
        h = ar.read_u32()
        attrs = [ar.read_u16() for _ in range(5)]
        lcnt = ar.read_u32()
        print(f"\n窗口{slot} @0x{start:X} present={present} title={title!r} {w}x{h} attrs={attrs} 层数={lcnt}")
        for li in range(lcnt):
            lflags = ar.read_u16()
            guid = ar.read_guid()
            lname = ar.read_std_wstring()
            ocnt = ar.read_u32()
            print(f"  层{li} flags={lflags} name={lname!r} 控件数={ocnt}")
            if ocnt:
                pos = ar.pos
                print(f"    第一个控件 @0x{pos:X} 类型字节=0x{stream[pos]:02X}")
                hexdump(stream[pos : pos + 96], pos)
                return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
