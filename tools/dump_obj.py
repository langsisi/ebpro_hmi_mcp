"""诊断：定位窗口0首个复合控件的真实边界候选。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi import container, sections  # noqa: E402
from ebpro_hmi.carchive import CArchiveError, Reader  # noqa: E402
from ebpro_hmi.objects import FieldReader, read_object  # noqa: E402


def hexdump(data: bytes, base: int, width: int = 16) -> None:
    for off in range(0, len(data), width):
        chunk = data[off : off + width]
        hexs = " ".join(f"{b:02X}" for b in chunk)
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        print(f"  {base + off:08X}  {hexs:<{width * 3}}  {text}")


def main() -> int:
    path = sys.argv[1]
    with open(path, "rb") as f:
        raw = f.read()
    stream, info = container.unpack(raw)
    ar = Reader(stream, archive_version=info.archive_version)
    ar.is_cmt_model = True
    win_slots, _, _ = sections._read_sections_1_to_5(ar)
    sections._read_raw_image_store(ar)
    ids: dict[int, str] = {}
    sections._read_pic_group_library(ar, ids)
    sections._read_pic_group_library(ar, ids)
    sections._read_sound_library(ar)

    # 窗口 0
    present = ar.read_u32()
    title = ar.read_cstring()
    w = ar.read_u32()
    h = ar.read_u32()
    ar.read_bytes(10)
    lcnt = ar.read_u32()
    print(f"窗口0 present={present} {title!r} {w}x{h} 层={lcnt}")
    for li in range(lcnt):
        ar.read_u16()
        ar.read_guid()
        print(f"  层{li} name={ar.read_std_wstring()!r}")
        ocnt = ar.read_u32()
        print(f"  控件数={ocnt}")
        start = ar.pos
        try:
            obj = read_object(FieldReader(ar, [], ""), "")
            print(f"  严格解析成功: {obj.class_name} 类型=0x{getattr(obj, 'part_type', 0):02X}")
            continue
        except CArchiveError as exc:
            print(f"  严格解析失败: {exc}")
        ar.pos = start
        # 手动: 读 class 头
        wt = ar.read_u16()
        schema = ar.read_u16()
        nl = ar.read_u16()
        name = ar.read_bytes(nl).decode("ascii")
        ar.load_array.append(("class", name, schema))
        body = ar.pos
        print(f"  class={name} body=0x{body:X} 类型字节=0x{ar.peek_at(body, 1)[0]:02X}")
        from ebpro_hmi.objects import COpaqueObject

        ar.load_array.append(COpaqueObject(name, ar.peek_at(body, 1)[0], body, body))
        cp = sections._class_index(ar, "CPartObject")
        cd = sections._class_index(ar, "CDrawObject")
        found = 0
        for cand in range(body + 16, min(ar.size, body + 131072)):
            if sections._is_plausible_boundary(
                ar, cand, 0, cp, cd, remaining_layers=0, remaining_win_slots=win_slots - 1
            ):
                print(f"  候选边界 0x{cand:X} (+{cand - body})")
                hexdump(stream[max(0, cand - 8) : cand + 48], max(0, cand - 8))
                found += 1
                if found >= 4:
                    break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
