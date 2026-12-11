"""EBPro 工程流的 Section 1..9 解析（窗口表与控件）。

只解析到窗口表结束（Section 9）为止：图片库、字体库、宏、标签库等后续节
与"改控件字段"无关，保持原字节不动即可。

字节级校验：窗口表读完后，紧接的是 Section 10（256×u32）与 Section 11 的
项目标题（8 字节后应出现 CStringW 魔数 FF FE FF）。这条校验能证明控件解析没有错位。
"""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field

from .carchive import CArchiveError, Reader
from .container import ContainerInfo
from .fields import Field
from .objects import CDrawObject, CObjectBase, COpaqueObject, CPartObject, FieldReader, read_object

MAGIC_112233 = 112233
WINDOW_AUX_TABLE_LEN = 256


@dataclass
class WindowLayer:
    flags: int
    guid: bytes
    name: str
    objects: list[CObjectBase] = dc_field(default_factory=list)


@dataclass
class WindowSlot:
    index: int
    present: int
    title: str
    width: int
    height: int
    attrs: tuple[int, int, int, int, int] = (0, 0, 0, 0, 0)
    layers: list[WindowLayer] = dc_field(default_factory=list)

    def objects(self):
        for layer_idx, layer in enumerate(self.layers):
            for obj in layer.objects:
                yield layer_idx, obj

    @property
    def widget_count(self) -> int:
        return sum(len(layer.objects) for layer in self.layers)


@dataclass
class Project:
    stream: bytes
    info: ContainerInfo
    fields: list[Field] = dc_field(default_factory=list)
    windows: dict[int, WindowSlot] = dc_field(default_factory=dict)
    win_slots: int = 0
    model_id: int = 0
    resolution: tuple[int, int] = (0, 0)
    end_pos: int = 0
    tail_verified: bool = False

    def occupied_windows(self) -> list[WindowSlot]:
        return [w for w in self.windows.values() if w.widget_count or w.title]

    def widgets(self):
        """遍历全部控件: (窗口号, 层号, 控件序号, 控件)。"""
        for win in sorted(self.windows.values(), key=lambda w: w.index):
            for layer_idx, layer in enumerate(win.layers):
                for obj_idx, obj in enumerate(layer.objects):
                    yield win.index, layer_idx, obj_idx, obj


# --------------------------------------------------------------------------
# Section 1..5（定长头）
# --------------------------------------------------------------------------


def _read_sections_1_to_5(ar: Reader) -> tuple[int, int, tuple[int, int]]:
    aver = ar.archive_version

    # Section 1
    if aver >= 0xDF:
        ar.read_u16()  # flags_36
    win_slots = ar.read_u32() if aver >= 0xD8 else 2000
    if aver >= 0x7C:
        ar.read_u32()  # custom_res_enable
        screen_w = ar.read_u16()
        screen_h = ar.read_u16()
    else:
        screen_w = screen_h = 0
    if aver >= 0x1C9:
        ar.read_u32()  # edit_seconds
    if aver >= 0x87:
        ar.read_u32()  # build_ver

    # Section 2
    if aver >= 0x80:
        ar.read_u16()
        has_entry = ar.read_u32()
        if has_entry != 0:
            raise CArchiveError(f"Section 2 附件头非空 (0x{ar.pos - 4:X})")

    # Section 3
    ar.read_u16()  # startup_win
    if aver >= 0xDD:
        ar.read_u8()
    for _ in range(12):
        ar.read_u16()
    magic = ar.read_u32()
    if magic != MAGIC_112233:
        raise CArchiveError(f"Section 3 magic 不符: 期望 112233, 实际 {magic} (0x{ar.pos - 4:X})")
    for _ in range(10):
        ar.read_u16()
    ar.read_u32()
    ar.read_u16()

    # Section 4
    if aver >= 0xBD:
        ar.read_byte_vec()

    # Section 5
    ar.read_u16()  # port_flags
    ar.read_u32()  # internal_proj_ver
    model_id = ar.read_u16()
    for _ in range(6):
        ar.read_u16()
    for _ in range(12):
        ar.read_u32()
    for _ in range(12):
        ar.read_u16()
    ar.read_u16()
    ar.read_u32()
    for _ in range(20):
        ar.read_u16()
    ar.read_u16()
    ar.read_u32()
    ar.read_bytes(6)
    if (0x1A2 <= aver < 0x1AF) or (0x1B2 <= aver < 0x1C3) or (aver >= 0x1C4):
        ar.read_u8()
    ar.read_bytes(3)
    if aver >= 0x1B1:
        ar.read_u8()
        ar.read_byte_vec()
    ar.read_u8()
    if aver >= 0x16:
        ar.read_u8()
    ar.read_u32()

    return win_slots, model_id, (screen_w, screen_h)


# --------------------------------------------------------------------------
# Section 6/7/8（资源库，只做精确跳读）
# --------------------------------------------------------------------------


def _read_raw_image_store(ar: Reader) -> int:
    ar.read_u32()  # store_version
    count = ar.read_u32()
    for _ in range(count):
        if ar.read_u8() != 0:
            ar.read_guid()
            ar.read_byte_vec()
    return count


def _read_wtk_poly_header(ar: Reader, id_to_type: dict[int, str]) -> str:
    tag = ar.read_u16()
    ar.read_u16()  # version
    if tag == 0x0000:
        return ""
    if tag == 0x0001:
        name_len = ar.read_u16()
        type_name = ar.read_bytes(name_len).decode("ascii")
        assigned_id = ar.read_u16()
        id_to_type[assigned_id] = type_name
        return type_name
    if tag not in id_to_type:
        raise CArchiveError(f"未知 wtk RTTI 标签 0x{tag:04X} (0x{ar.pos - 4:X})")
    return id_to_type[tag]


PICGROUP_BITMAP_TYPE = "class PicGroup<class BitmapPicture>"
BITMAP_PICTURE_TYPE = "class BitmapPicture"
PICGROUP_SHAPE_TYPE = "class PicGroup<class ShapePicture>"
SHAPE_PICTURE_TYPE = "class ShapePicture"


def _read_pic_group_library(ar: Reader, id_to_type: dict[int, str]) -> tuple[int, int]:
    lib_ver = ar.read_u16()
    ar.read_u16()
    ar.read_std_wstring()
    group_count = ar.read_u32()
    bitmap_states = 0
    shape_states = 0
    scratch: list[Field] = []
    fr = FieldReader(ar, scratch, "picgroup.")
    for _ in range(group_count):
        _read_wtk_poly_header(ar, id_to_type)
        ar.read_std_wstring()
        state_count = ar.read_u32()
        for _ in range(state_count):
            state_type = _read_wtk_poly_header(ar, id_to_type)
            if state_type == BITMAP_PICTURE_TYPE:
                ar.read_u16()
                ar.read_guid()
                ar.read_u32()
                ar.read_u32()
                ar.read_u32()
                bitmap_states += 1
            elif state_type == SHAPE_PICTURE_TYPE:
                ar.read_u32()  # width
                ar.read_u32()  # height
                draw_count = ar.read_u32()
                for _ in range(draw_count):
                    obj = CDrawObject()
                    obj.read_from(fr.sub("shape.", obj.fields), "shape.")
                part_count = ar.read_u32()
                for _ in range(part_count):
                    obj = CPartObject()
                    obj.read_from(fr.sub("shape.", obj.fields), "shape.")
                shape_states += 1
            else:
                raise CArchiveError(f"不支持的图片组状态类型 {state_type!r} (0x{ar.pos:X})")
        ar.read_guid()
    if lib_ver >= 4:
        ar.read_std_wstring()
    ar.read_u16()  # bank_ver
    bank_cnt = ar.read_u32()
    for _ in range(bank_cnt):
        if ar.read_u8() != 0:
            ar.read_std_wstring()
            ar.read_std_wstring()
    return bitmap_states, shape_states


def _read_sound_library(ar: Reader) -> int:
    ar.read_u16()
    count = ar.read_u32()
    for _ in range(count):
        ar.read_u16()
        ar.read_std_wstring()
        ar.read_byte_vec()
        ar.read_guid()
    ar.read_u16()
    path_cnt = ar.read_u32()
    for _ in range(path_cnt):
        ar.read_std_wstring()
    return count


# --------------------------------------------------------------------------
# Section 9：窗口表
# --------------------------------------------------------------------------

WTK_CPART_TYPES = ({0x25, 0x3D} | set(range(0x44, 0x76))) - {0x50, 0x6B}


def _u16(ar: Reader, pos: int) -> int:
    return int.from_bytes(ar.peek_at(pos, 2), "little")


def _u32(ar: Reader, pos: int) -> int:
    return int.from_bytes(ar.peek_at(pos, 4), "little")


def _class_index(ar: Reader, class_name: str) -> int:
    idx = 0
    for i, entry in enumerate(ar.load_array):
        if getattr(entry, "class_name", None) == class_name:
            idx = i
    return idx


def _is_meaningful_text(s: str) -> bool:
    """过滤乱码：允许中文/英文/常见符号，拒绝控制符与 Unicode 私用区。"""
    if not s:
        return True
    for ch in s:
        code = ord(ch)
        if 0xE000 <= code <= 0xF8FF or code < 0x20:
            return False
        if not ch.isprintable():
            return False
    return True


def _peek_cstring(ar: Reader, pos: int) -> tuple[str, int] | None:
    """在不移动游标的前提下读一个 CStringW，返回 (文本, 结束位置)。"""
    if ar.peek_at(pos, 3) != b"\xff\xfe\xff":
        return None
    n = ar.peek_at(pos + 3, 1)
    if not n or n[0] >= 0xFF:
        return None
    count = n[0]
    end = pos + 4 + count * 2
    if end > ar.size:
        return None
    text = ar.peek_at(pos + 4, count * 2).decode("utf-16-le", errors="ignore")
    return text, end


def _looks_like_window_slot(ar: Reader, pos: int) -> bool:
    """严格校验 pos 处是否为一个合法窗口槽（present=0 也算）。"""
    if pos + 4 > ar.size:
        return False
    present = _u32(ar, pos)
    if present == 0:
        return True
    if present != 1:
        return False
    parsed = _peek_cstring(ar, pos + 4)
    if parsed is None:
        return False
    title, cur = parsed
    if not _is_meaningful_text(title) or len(title) > 128:
        return False
    if cur + 8 > ar.size:
        return False
    width, height = _u32(ar, cur), _u32(ar, cur + 4)
    if not (1 <= width <= 8192 and 1 <= height <= 8192):
        return False
    cur += 8 + 10  # 5 × u16 属性
    if cur + 4 > ar.size:
        return False
    layer_count = _u32(ar, cur)
    if not (1 <= layer_count <= 8):
        return False
    cur += 4
    # 第一层头部: u16 标志 + GUID + 名称 + 控件数
    if cur + 18 > ar.size or _u16(ar, cur) > 0x0F:
        return False
    cur += 18
    name_len = _u16(ar, cur)
    if name_len > 128 or cur + 2 + name_len + 4 > ar.size:
        return False
    try:
        layer_name = ar.peek_at(cur + 2, name_len).decode("utf-8")
    except UnicodeDecodeError:
        return False
    return _is_meaningful_text(layer_name) and _u32(ar, cur + 2 + name_len) <= 2000


def _is_plausible_boundary(
    ar: Reader,
    pos: int,
    remaining_in_layer: int,
    cpart_idx: int,
    cdraw_idx: int,
    *,
    remaining_layers: int = 0,
    remaining_win_slots: int = 0,
) -> bool:
    """判断 pos 是否是"下一个控件 / 下一层 / 下一个窗口 / Section 10"的精确边界。"""
    n = ar.size
    if remaining_in_layer > 0:
        if pos + 6 > n:
            return False
        w = _u16(ar, pos)
        if w == 0xFFFF:
            sch = _u16(ar, pos + 2)
            nl = _u16(ar, pos + 4)
            if sch == 1 and nl in (11, 12) and pos + 6 + nl <= n:
                return ar.peek_at(pos + 6, nl) in (b"CPartObject", b"CDrawObject")
            return False
        if cpart_idx > 0 and w == (0x8000 | cpart_idx):
            t = ar.peek_at(pos + 2, 1)
            if not t or not (0x14 <= t[0] <= 0x75):
                return False
            if ar.peek_at(pos + 3, 3) == b"\xff\xfe\xff":
                return True
            if t[0] == 0x48 and pos + 7 <= n:
                return (_u16(ar, pos + 3), _u16(ar, pos + 5)) in ((1, 2), (1, 3), (1, 4))
            if t[0] in WTK_CPART_TYPES and pos + 9 <= n:
                v1, v2, v3 = _u16(ar, pos + 3), _u16(ar, pos + 5), _u16(ar, pos + 7)
                return 1 <= v1 <= 15 and v2 in (2, 3, 4, 5, 6) and v3 in (0, 1, 2, 3, 4)
            return False
        if cdraw_idx > 0 and w == (0x8000 | cdraw_idx):
            t = ar.peek_at(pos + 2, 1)
            return bool(
                t
                and 2 <= t[0] <= 10
                and pos + 72 <= n
                and _u16(ar, pos + 7) <= 512
                and ar.peek_at(pos + 68, 4) == b"\xff\xff\xff\xff"
            )
        return False

    if remaining_layers > 0:
        if pos + 24 > n:
            return False
        if _u16(ar, pos) <= 0x0F:
            llen = _u16(ar, pos + 18)
            if 1 <= llen <= 64 and pos + 20 + llen + 4 <= n:
                try:
                    name = ar.peek_at(pos + 20, llen).decode("utf-8")
                except UnicodeDecodeError:
                    return False
                if all(ch.isprintable() for ch in name):
                    return _u32(ar, pos + 20 + llen) <= 5000
        return False

    # 最后一层最后一个控件之后：候选必须是合法窗口槽，且能一路对齐到 Section 10/11
    if remaining_win_slots <= 0 or not _looks_like_window_slot(ar, pos):
        return False
    return _verify_remaining_windows_to_sec11(ar, pos, remaining_win_slots)


def _verify_remaining_windows_to_sec11(ar: Reader, start_pos: int, remaining_win_slots: int) -> bool:
    """从 start_pos 干跑剩余窗口槽，检查是否精确对齐到 Section 10 + Section 11。"""
    probe = Reader(bytes(ar._buf), archive_version=ar.archive_version)
    probe.is_cmt_model = ar.is_cmt_model
    probe.load_array = list(ar.load_array)
    probe.pos = start_pos
    aver = probe.archive_version
    try:
        for rem in range(remaining_win_slots - 1, -1, -1):
            present = probe.read_u32()
            if present == 0:
                continue
            if present != 1:
                return False
            probe.read_cstring()
            ww = probe.read_u32()
            wh = probe.read_u32()
            if not (1 <= ww <= 8192 and 1 <= wh <= 8192):
                return False
            probe.read_bytes(10)
            if aver >= 0xDF:
                lcnt = probe.read_u32()
                if lcnt > 64:
                    return False
                for l_idx in range(lcnt):
                    probe.read_u16()
                    probe.read_guid()
                    probe.read_std_wstring()
                    ocnt = probe.read_u32()
                    _read_layer_objects(probe, ocnt, lcnt - 1 - l_idx, rem)
            else:
                probe.read_count()
        title_off = probe.pos + WINDOW_AUX_TABLE_LEN * 4 + 8
        return title_off + 4 <= probe.size and probe.peek_at(title_off, 3) == b"\xff\xfe\xff"
    except Exception:
        return False


def _read_opaque_object(
    ar_reader: Reader,
    prefix: str,
    start: int,
    remaining_in_layer: int,
    remaining_layers: int,
    remaining_win_slots: int,
) -> CObjectBase:
    """结构未知控件：读 class 头 + 扫描边界，整块原样保留。"""
    w = ar_reader.read_u16()
    cls_name = "CPartObject"
    if w == 0xFFFF:
        schema = ar_reader.read_u16()
        name_len = ar_reader.read_u16()
        cls_name = ar_reader.read_bytes(name_len).decode("ascii")
        ar_reader.load_array.append(("class", cls_name, schema))
    elif w == 0x7FFF:
        tag = ar_reader.read_u32()
        entry = ar_reader.load_array[tag & 0x7FFFFFFF]
        cls_name = entry[1]
    else:
        entry = ar_reader.load_array[w & 0x7FFF]
        cls_name = entry[1]

    body_start = ar_reader.pos
    part_type = ar_reader.peek_at(body_start, 1)[0]
    obj = COpaqueObject(cls_name, part_type, body_start, body_start)
    ar_reader.load_array.append(obj)

    cpart_idx = _class_index(ar_reader, "CPartObject")
    cdraw_idx = _class_index(ar_reader, "CDrawObject")
    limit = min(ar_reader.size, body_start + 131072)
    end_pos = -1
    for cand in range(body_start + 16, limit):
        if _is_plausible_boundary(
            ar_reader, cand, remaining_in_layer, cpart_idx, cdraw_idx,
            remaining_layers=remaining_layers, remaining_win_slots=remaining_win_slots,
        ):
            end_pos = cand
            break
    if end_pos < 0:
        raise CArchiveError(f"无法界定复合控件边界 type=0x{part_type:02X} (0x{body_start:X})")

    # 尾部 0 字节与空窗口槽(present=0)的歧义：候选位置后若仍是 0，验证剩余窗口能否精确对齐
    if (
        remaining_in_layer == 0
        and remaining_layers == 0
        and remaining_win_slots > 0
        and end_pos + 4 <= ar_reader.size
        and _u32(ar_reader, end_pos) == 0
    ):
        alt = end_pos
        while alt + 4 <= limit and _is_plausible_boundary(
            ar_reader, alt, 0, cpart_idx, cdraw_idx,
            remaining_layers=0, remaining_win_slots=remaining_win_slots,
        ):
            if _verify_remaining_windows_to_sec11(ar_reader, alt, remaining_win_slots):
                end_pos = alt
                break
            if _u32(ar_reader, alt) != 0:
                break
            alt += 4

    obj.body_end = end_pos
    obj.span = (start, end_pos)
    ar_reader.pos = end_pos
    return obj


def _read_object_resilient(
    ar: Reader,
    fields: list[Field],
    prefix: str,
    remaining_in_layer: int,
    remaining_layers: int,
    remaining_win_slots: int,
) -> CObjectBase | None:
    """先按结构严格解析；失败则退回边界扫描，保证仍能往后走。"""
    saved_pos = ar.pos
    saved_len = len(ar.load_array)
    try:
        w = _u16(ar, ar.pos)
        if w != 0xFFFF and (w & 0x8000) == 0:
            raise CArchiveError(f"层内对象标签异常 0x{w:04X} (0x{ar.pos:X})")
        obj = read_object(FieldReader(ar, fields, prefix), prefix)
        if obj is not None and remaining_in_layer > 0:
            nxt = _u16(ar, ar.pos)
            if nxt != 0xFFFF and (nxt & 0x8000) == 0:
                raise CArchiveError(f"对象后标签错位 0x{nxt:04X} (0x{ar.pos:X})")
        return obj
    except CArchiveError:
        ar.pos = saved_pos
        del ar.load_array[saved_len:]
        return _read_opaque_object(
            ar, prefix, saved_pos, remaining_in_layer, remaining_layers, remaining_win_slots
        )


def _read_layer_objects(ar: Reader, obj_count: int, remaining_layers: int, remaining_win_slots: int) -> list[CObjectBase]:
    return _read_layer_objects_into(ar, [], "", obj_count, remaining_layers, remaining_win_slots)


def _read_layer_objects_into(
    ar: Reader,
    fields: list[Field],
    prefix: str,
    obj_count: int,
    remaining_layers: int,
    remaining_win_slots: int,
) -> list[CObjectBase]:
    objs: list[CObjectBase] = []
    for obj_idx in range(obj_count):
        obj_prefix = f"{prefix}控件{obj_idx}/"
        obj = _read_object_resilient(
            ar, fields, obj_prefix, obj_count - 1 - obj_idx, remaining_layers, remaining_win_slots
        )
        if obj is not None:
            objs.append(obj)
    return objs


def _read_window_table(ar: Reader, win_slots: int, fields: list[Field]) -> dict[int, WindowSlot]:
    aver = ar.archive_version
    windows: dict[int, WindowSlot] = {}
    for slot_idx in range(win_slots):
        present = ar.read_u32()
        # 槽 0/1/2 即使 present=0 也带窗口体（EBPro 系统窗口）
        if present == 0 and slot_idx > 2 and aver > 0x0D:
            continue
        title = ar.read_cstring()
        width = ar.read_u32()
        height = ar.read_u32()
        attrs = (ar.read_u16(), ar.read_u16(), ar.read_u16(), ar.read_u16(), ar.read_u16())
        layers: list[WindowLayer] = []
        if aver >= 0xDF:
            layer_count = ar.read_u32()
            for layer_idx in range(layer_count):
                layer_flags = ar.read_u16()
                layer_guid = ar.read_guid()
                layer_name = ar.read_std_wstring()
                obj_count = ar.read_u32()
                objs = _read_layer_objects_into(
                    ar, fields, f"窗口{slot_idx}/层{layer_idx}/",
                    obj_count, layer_count - 1 - layer_idx, win_slots - 1 - slot_idx,
                )
                layers.append(WindowLayer(layer_flags, layer_guid, layer_name, objs))
        else:
            obj_count = ar.read_count()
            objs = _read_layer_objects_into(ar, fields, f"窗口{slot_idx}/", obj_count, 0, win_slots - 1 - slot_idx)
            layers.append(WindowLayer(0, b"\x00" * 16, "Layer 1", objs))
        windows[slot_idx] = WindowSlot(slot_idx, present, title, width, height, attrs, layers)
    return windows


def _verify_tail(ar: Reader) -> bool:
    """窗口表之后必须是 Section 10（256×u32） + Section 11 的 CStringW 项目标题。"""
    probe = ar.pos + WINDOW_AUX_TABLE_LEN * 4 + 8
    if probe + 3 > ar.size:
        return False
    return ar.peek_at(probe, 3) == b"\xff\xfe\xff"


# --------------------------------------------------------------------------
# 对外入口
# --------------------------------------------------------------------------


def parse(stream: bytes, info: ContainerInfo, *, is_cmt_model: bool = True) -> Project:
    ar = Reader(stream, archive_version=info.archive_version)
    ar.is_cmt_model = is_cmt_model
    fields: list[Field] = []

    win_slots, model_id, resolution = _read_sections_1_to_5(ar)
    if info.archive_version >= 0x38:
        _read_raw_image_store(ar)
    if info.archive_version >= 0x38:
        id_to_type: dict[int, str] = {}
        _read_pic_group_library(ar, id_to_type)
        _read_pic_group_library(ar, id_to_type)
    if info.archive_version >= 0x5C:
        _read_sound_library(ar)

    windows = _read_window_table(ar, win_slots, fields)

    project = Project(stream=stream, info=info, fields=fields, windows=windows,
                      win_slots=win_slots, model_id=model_id, resolution=resolution, end_pos=ar.pos)
    project.tail_verified = _verify_tail(ar)
    return project
