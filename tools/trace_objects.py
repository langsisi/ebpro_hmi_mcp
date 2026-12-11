"""诊断：逐窗口打印控件解析轨迹，定位首个错位点。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ebpro_hmi import container, sections  # noqa: E402
from ebpro_hmi.carchive import CArchiveError, Reader  # noqa: E402

LOG: list[str] = []
_orig = sections._read_object_resilient


def _traced(ar, fields, prefix, remaining_in_layer, remaining_layers, remaining_win_slots):
    start = ar.pos
    try:
        obj = _orig(ar, fields, prefix, remaining_in_layer, remaining_layers, remaining_win_slots)
    except CArchiveError as exc:
        LOG.append(f"{prefix} @0x{start:X} 失败: {exc}")
        raise
    kind = obj.class_name if obj is not None else "None"
    extra = ""
    if obj is not None:
        t = getattr(obj, "part_type", None)
        if t is not None:
            extra = f" 类型=0x{t:02X}"
        d = getattr(obj, "description", "")
        if d:
            extra += f" 描述={d!r}"
    LOG.append(f"{prefix} @0x{start:X}..0x{ar.pos:X} ({ar.pos - start}B) {kind}{extra}")
    return obj


sections._read_object_resilient = _traced


def main() -> int:
    path = sys.argv[1]
    max_win = int(sys.argv[2]) if len(sys.argv) > 2 else 6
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

    for slot in range(max_win):
        start = ar.pos
        present = ar.read_u32()
        if present == 0 and slot > 2:
            continue
        title = ar.read_cstring()
        w = ar.read_u32()
        h = ar.read_u32()
        ar.read_bytes(10)
        lcnt = ar.read_u32()
        print(f"\n=== 窗口{slot} @0x{start:X} present={present} {title!r} {w}x{h} 层={lcnt}")
        for li in range(lcnt):
            ar.read_u16()
            ar.read_guid()
            lname = ar.read_std_wstring()
            ocnt = ar.read_u32()
            print(f"  层{li} {lname!r} 控件数={ocnt} @0x{ar.pos:X}")
            n0 = len(LOG)
            try:
                sections._read_layer_objects_into(
                    ar, [], f"窗口{slot}/层{li}/", ocnt, lcnt - 1 - li, win_slots - 1 - slot
                )
            except CArchiveError as exc:
                print("\n".join(LOG[n0:]))
                print(f"  !! {exc}")
                return 1
            for line in LOG[n0:]:
                print("    " + line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
