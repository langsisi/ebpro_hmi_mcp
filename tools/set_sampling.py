"""批量修改"资料取样"（Data Sampling）中存盘通道的小数点位数。

资料取样条目在工程流里的结构（每个通道 11 字节）:
    +0..1  资料格式        (u16)
    +2..3  小数点以上位数  (u16)
    +4..5  保留
    +6..7  小数点以下位数  (u16)   ← 本工具修改的字段
    +8..10 保留

通道表用"01 00 03 00 00 00"模式 + 11 字节等距重复来识别，避免全量重建。

用法:
    set_sampling.py <源工程> <输出工程> [--位数 2] [--表 "1,2,3"] [--只读]

示例:
    python tools/set_sampling.py a.cmtp b.cmtp --位数 2          # 全部通道改为 2 位小数
    python tools/set_sampling.py a.cmtp b.cmtp --位数 2 --表 "1"  # 只改第 1 张表（A腔）
    python tools/set_sampling.py a.cmtp --只读                     # 只列出通道表，不写文件
"""

from __future__ import annotations

import struct
import sys

sys.path.insert(0, ".")

from ebpro_hmi import container
from ebpro_hmi.fields import apply_patches

REC_SIZE = 11
NEEDLE = bytes.fromhex("010003000000")
FRAC_OFFSET = 6


def find_tables(stream: bytes) -> list[list[int]]:
    """返回每张通道表的记录起点列表（间隔正好 11 字节、至少 5 条）。"""
    hits: list[int] = []
    i = stream.find(NEEDLE)
    while i != -1:
        hits.append(i)
        i = stream.find(NEEDLE, i + 1)
    if not hits:
        return []

    tables: list[list[int]] = []
    cur = [hits[0]]
    for prev, nxt in zip(hits, hits[1:]):
        if nxt - prev == REC_SIZE:
            cur.append(nxt)
        else:
            if len(cur) >= 5:
                tables.append(cur)
            cur = [nxt]
    if len(cur) >= 5:
        tables.append(cur)
    return tables


def read_frac(stream: bytes, pos: int) -> int:
    return struct.unpack_from("<H", stream, pos + FRAC_OFFSET)[0]


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 1
    src = argv[1]
    read_only = "--只读" in argv
    opts: dict[str, str] = {}
    i = 2 if read_only else 3
    while i < len(argv):
        key = argv[i].lstrip("-")
        if key in ("位数", "表") and i + 1 < len(argv):
            opts[key] = argv[i + 1]
            i += 2
        elif key == "只读":
            i += 1
        else:
            print(f"未知参数: {argv[i]}")
            return 1

    if not read_only and len(argv) < 3:
        print("需要 <输出工程>")
        return 1
    dst = argv[2] if not read_only else ""

    stream, info = container.load_file(src)
    tables = find_tables(stream)
    if not tables:
        print("没有找到资料取样通道表")
        return 1

    picked = range(len(tables))
    if "表" in opts:
        picked = [int(x) - 1 for x in opts["表"].split(",")]

    target = int(opts["位数"]) if "位数" in opts else None
    print(f"共 {len(tables)} 张通道表:")
    for idx, table in enumerate(tables):
        fracs = sorted({read_frac(stream, p) for p in table})
        mark = "→" if idx in picked else " "
        print(f" {mark} 表{idx + 1}: 起点 0x{table[0]:X}  条数 {len(table)}  小数位 {fracs}")

    if read_only or target is None:
        return 0

    patches = []
    for idx in picked:
        for p in tables[idx]:
            off = p + FRAC_OFFSET
            if struct.unpack_from("<H", stream, off)[0] != target:
                patches.append((off, off + 2, struct.pack("<H", target)))

    new_stream = apply_patches(stream, patches) if patches else stream

    # 回读校验：重新检测通道表，目标表的小数位必须全部等于期望值
    check_tables = find_tables(new_stream)
    if len(check_tables) != len(tables):
        raise SystemExit(f"校验失败: 改写后通道表数量 {len(check_tables)} != {len(tables)}")
    for idx in picked:
        got = {read_frac(new_stream, p) for p in check_tables[idx]}
        if got != {target}:
            raise SystemExit(f"校验失败: 表{idx + 1} 小数位为 {sorted(got)}，期望 {target}")

    out = container.pack(new_stream, info)
    with open(dst, "wb") as f:
        f.write(out)
    print(f"\n已保存 {dst}")
    print(f"  修改 {len(patches)} 处, 文件 {len(out)} 字节, stream 变化 {len(new_stream) - len(stream)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
