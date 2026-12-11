"""诊断：从指定偏移干跑剩余窗口，看在哪一步对不齐。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi import container, sections  # noqa: E402
from ebpro_hmi.carchive import CArchiveError, Reader  # noqa: E402


def main() -> int:
    path = sys.argv[1]
    start = int(sys.argv[2], 0)
    slots = int(sys.argv[3]) if len(sys.argv) > 3 else 1999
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

    probe = Reader(stream, archive_version=info.archive_version)
    probe.is_cmt_model = True
    probe.pos = ar.pos  # 窗口表起点
    # 先按真实顺序登记窗口0的类表（窗口0只有一个复合控件）
    probe.read_u32()
    probe.read_cstring()
    probe.read_u32()
    probe.read_u32()
    probe.read_bytes(10)
    lcnt0 = probe.read_u32()
    for _ in range(lcnt0):
        probe.read_u16()
        probe.read_guid()
        probe.read_std_wstring()
        ocnt = probe.read_u32()
        for _ in range(ocnt):
            wt = probe.read_u16()
            schema = probe.read_u16()
            nl = probe.read_u16()
            name = probe.read_bytes(nl).decode("ascii")
            probe.load_array.append(("class", name, schema))
            from ebpro_hmi.objects import COpaqueObject

            probe.load_array.append(COpaqueObject(name, stream[probe.pos], probe.pos, probe.pos))
            probe.pos = int(sys.argv[2], 0)
    probe.pos = start
    aver = probe.archive_version
    idx = 0
    for rem in range(slots - 1, -1, -1):
        try:
            present = probe.read_u32()
            if present == 0:
                continue
            title = probe.read_cstring()
            ww = probe.read_u32()
            wh = probe.read_u32()
            probe.read_bytes(10)
            lcnt = probe.read_u32()
            print(f"槽{idx} @0x{probe.pos:X} present={present} title={title!r} {ww}x{wh} 层={lcnt}")
            for li in range(lcnt):
                probe.read_u16()
                probe.read_guid()
                lname = probe.read_std_wstring()
                ocnt = probe.read_u32()
                print(f"   层{li} {lname!r} 控件={ocnt} @0x{probe.pos:X}")
                try:
                    sections._read_layer_objects_into(probe, [], "", ocnt, lcnt - 1 - li, rem)
                except CArchiveError as exc:
                    print(f"   !! 层内控件解析失败 @0x{probe.pos:X}: {exc}")
                    return 1
                print(f"   层结束 @0x{probe.pos:X}")
        except CArchiveError as exc:
            print(f"!! 槽{idx} 失败 @0x{probe.pos:X}: {exc}")
            return 1
        idx += 1
        if idx > 12:
            print("...")
            break
    print(f"干跑结束 @0x{probe.pos:X}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
