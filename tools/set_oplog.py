"""按窗口批量设置控件的"操作记录"（启用 / 描述来源 / 自定义描述文本）。

用法:
    set_oplog.py <源工程> <输出工程> --窗口 "窗口名" [--类型 "1B"] \
        [--启用 1] [--来源 元件描述|自定义] [--文本 "自定义文字"] [--地址 "关键字1,关键字2"]

字段含义（0x1B 等走通用 CPartObject 的控件）:
    op_log_enabled  1=启用操作记录, 0=禁用
    op_log_source   4=来源"元件描述", 6=来源"自定义"
    security_str1   操作记录标签名（EBPro 自动生成，脚本不改）
    security_str2   来源为"自定义"时显示的文字

示例:
    # 把某页所有开关的操作记录启用，来源改为元件描述（自定义文本清空）
    python tools/set_oplog.py a.cmtp b.cmtp --窗口 "手动操作-腔体门" --类型 "1B" --启用 1 --来源 元件描述 --文本 ""

    # 只处理地址含 CylManClose 的控件，禁用操作记录
    python tools/set_oplog.py a.cmtp b.cmtp --窗口 "手动操作-腔体门" --类型 "1B" --地址 "CylManClose" --启用 0
"""

from __future__ import annotations

import sys

sys.path.insert(0, ".")

from ebpro_hmi.document import Document

SOURCE_MAP = {"元件描述": 4, "自定义": 6}


def parse_args(argv: list[str]) -> tuple[str, str, dict[str, str]]:
    if len(argv) < 3:
        print(__doc__)
        raise SystemExit(1)
    src, dst = argv[1], argv[2]
    opts: dict[str, str] = {}
    i = 3
    while i < len(argv):
        key = argv[i].lstrip("-")
        if key not in ("窗口", "类型", "启用", "来源", "文本", "地址", "清空文本"):
            print(f"未知参数: {argv[i]}")
            raise SystemExit(1)
        if i + 1 >= len(argv):
            print(f"参数 {argv[i]} 缺少值")
            raise SystemExit(1)
        opts[key] = argv[i + 1]
        i += 2
    return src, dst, opts


def main(argv: list[str]) -> int:
    src, dst, opts = parse_args(argv)
    if "窗口" not in opts:
        print("需要 --窗口")
        return 2

    types = tuple(int(t, 16) for t in opts["类型"].split(",")) if opts.get("类型") else None
    enabled = int(opts["启用"]) if "启用" in opts else None
    source = SOURCE_MAP[opts["来源"]] if "来源" in opts else None
    text = opts.get("文本")
    if "清空文本" in opts:
        text = ""  # PowerShell 传空字符串会丢失参数，用 --清空文本 1 代替
    addr_filters = [a for a in opts.get("地址", "").split(",") if a]

    doc = Document.load(src)
    widgets = doc.locate_window(opts["窗口"], part_types=types)
    if addr_filters:
        widgets = [w for w in widgets if any(f in str(w.addresses[0]) for f in addr_filters)]

    changed = 0
    for w in widgets:
        addr = str(w.addresses[0]) if w.addresses else "?"
        if enabled is not None and "op_log_enabled" in w.fields:
            doc.set(w, "op_log_enabled", enabled)
        if source is not None and "op_log_source" in w.fields:
            doc.set(w, "op_log_source", source)
        if text is not None and "security_str2" in w.fields:
            doc.set(w, "security_str2", text)
        changed += 1
        text_show = repr(text) if text is not None else "不变"
        print(
            f"  @0x{w.offset:08X} {addr:<38} "
            f"启用={enabled if enabled is not None else '不变'} "
            f"来源={'元件描述' if source == 4 else '自定义' if source == 6 else '不变'} "
            f"文本={text_show}"
        )

    if not changed:
        print("没有匹配的控件")
        return 1

    result = doc.save(dst)
    print(f"\n已保存 {dst}")
    print(f"  控件 {result['changed_widgets']} 个, 字段 {result['changed_fields']} 处, 文件 {result['bytes']} 字节")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
