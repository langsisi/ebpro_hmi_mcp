"""威纶通 EasyBuilder Pro 工程 (.emtp/.cmtp) 编辑 MCP —— stdio JSON-RPC，零第三方依赖。

工具:
    hmi_open            打开工程
    hmi_find_widgets    按描述/标签/地址/类型定位控件
    hmi_set_widgets     批量改字段（标签地址 / 范围上下限 / 描述 / 设备名）
    hmi_apply_csv       按 CSV 批量改
    hmi_save            保存并自校验
    hmi_verify          只读自检（解析 → 重打包 → 字节比对）

设计要点:
    * 不改工程结构，只按"字段字节跨度"原位替换，其余字节原样保留；
    * 保存前用新流重新定位被改控件并逐字段比对，不一致就中止；
    * 未做任何修改时，重打包必须与原始文件逐字节一致。
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ebpro_hmi import container  # noqa: E402
from ebpro_hmi.anchor import Widget  # noqa: E402
from ebpro_hmi.document import Document, DocumentError  # noqa: E402

SERVER_INFO = {"name": "ebpro-hmi", "version": "0.1.0"}
PROTOCOL_VERSION = "2024-11-05"

_SESSIONS: dict[str, Document] = {}
_CURRENT: str | None = None


# --------------------------------------------------------------------------
# 会话与工具实现
# --------------------------------------------------------------------------


def _doc(file: str | None) -> Document:
    global _CURRENT
    if file:
        if file not in _SESSIONS:
            _SESSIONS[file] = Document.load(file)
        _CURRENT = file
        return _SESSIONS[file]
    if _CURRENT is None:
        raise DocumentError("还没有打开工程，请先调用 hmi_open")
    return _SESSIONS[_CURRENT]


def _widget_brief(w: Widget) -> dict:
    return {
        "offset": hex(w.offset),
        "part_type": f"0x{w.part_type:02X}",
        "type_name": w.type_name,
        "description": w.description,
        "slots": [
            {
                "index": i,
                "device": s.device_name,
                "address": s.address_str,
                "tag": s.tag_name,
                "tag_type": s.tag_type,
                "data_width": s.data_width,
            }
            for i, s in enumerate(w.slots)
            if s.device_name or s.address_str or s.tag_name
        ],
        "limits": list(w.limits) if w.limits is not None else None,
        "editable_fields": sorted(w.fields),
    }


def tool_open(args: dict) -> dict:
    path = args["file"]
    doc = Document.load(path)
    _SESSIONS[path] = doc
    global _CURRENT
    _CURRENT = path
    return {
        "file": path,
        "format": f"0x{doc.info.format:X}",
        "format2": f"0x{doc.info.format2:X}",
        "ebpro_version": doc.info.version,
        "archive_version": f"0x{doc.info.archive_version:X}",
        "bytes": len(doc.raw),
        "encrypted": doc.info.encrypted,
    }


def tool_find(args: dict) -> dict:
    doc = _doc(args.get("file"))
    hits = doc.locate(
        description=args.get("description"),
        tag=args.get("tag"),
        limit=int(args.get("limit", 100)),
    )
    if args.get("part_type") is not None:
        wanted = int(str(args["part_type"]), 0)
        hits = [w for w in hits if w.part_type == wanted]
    return {"count": len(hits), "widgets": [_widget_brief(w) for w in hits]}


def _apply_item(doc: Document, item: dict) -> dict:
    desc = item.get("description")
    if not desc:
        raise DocumentError("每一项都需要 description（控件描述）")
    hits = doc.locate(description=desc)
    if not hits:
        raise DocumentError(f"找不到描述为 {desc!r} 的控件")
    if len(hits) > 1 and not item.get("index"):
        raise DocumentError(f"描述 {desc!r} 命中 {len(hits)} 个控件，请加 index 指定第几个（从 0 开始）")
    widget = hits[int(item.get("index", 0)) if len(hits) > 1 else 0]

    changed: list[str] = []
    tag = item.get("tag")
    if tag:
        target_slot = item.get("slot")
        if target_slot is None:
            target_slot = _pick_tag_slot(widget)
        doc.set(widget, f"slot{int(target_slot)}.tag", tag)
        changed.append(f"slot{int(target_slot)}.tag={tag}")

    limits = item.get("limits")
    if limits:
        doc.set_limits(widget, limits)
        changed.append(f"limits={list(limits)}")

    new_desc = item.get("new_description")
    if new_desc:
        doc.set_description(widget, new_desc)
        changed.append(f"description={new_desc}")

    device = item.get("device")
    if device:
        slot = int(item.get("device_slot", 0))
        doc.set(widget, f"slot{slot}.device_name", device)
        changed.append(f"slot{slot}.device_name={device}")

    for key, value in (item.get("fields") or {}).items():
        doc.set(widget, key, value)
        changed.append(f"{key}={value}")

    return {"description": desc, "offset": hex(widget.offset), "changed": changed}


def _pick_tag_slot(widget: Widget) -> int:
    """选默认改哪个地址槽：优先右侧（输入/显示用），其次是 0 号。"""
    for slot in (3, 4, 5):
        if widget.slots[slot].tag_name or widget.slots[slot].address_str not in ("", "0"):
            return slot
    if widget.slots[0].address_str:
        return 0
    return 3


def tool_set(args: dict) -> dict:
    doc = _doc(args.get("file"))
    items = args.get("items") or []
    if not items:
        raise DocumentError("items 不能为空")
    results = [_apply_item(doc, item) for item in items]
    total = sum(len(r["changed"]) for r in results)
    return {"updated_widgets": len(results), "updated_fields": total, "details": results}


def tool_apply_csv(args: dict) -> dict:
    doc = _doc(args.get("file"))
    path = args["csv_path"]
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    items = []
    for row in rows:
        item: dict = {"description": (row.get("描述") or row.get("description") or "").strip()}
        if not item["description"]:
            continue
        tag = (row.get("标签") or row.get("新标签") or row.get("tag") or "").strip()
        if tag:
            item["tag"] = tag
        limits = [(row.get(k) or "").strip() for k in ("设备下限", "设备上限", "输入下限", "输入上限")]
        if all(limits):
            item["limits"] = [float(x) for x in limits]
        new_desc = (row.get("新描述") or "").strip()
        if new_desc:
            item["new_description"] = new_desc
        items.append(item)
    if not items:
        raise DocumentError("CSV 里没有有效行")
    return tool_set({"items": items})


def tool_save(args: dict) -> dict:
    doc = _doc(args.get("file"))
    out_path = args.get("out_path")
    if not out_path:
        raise DocumentError("需要 out_path（建议另存为新文件名，不要覆盖原工程）")
    if Path(out_path).resolve() == Path(_CURRENT or "").resolve():
        raise DocumentError("拒绝覆盖原文件，请另存为新文件名")
    return doc.save(out_path)


def tool_verify(args: dict) -> dict:
    path = args["file"]
    with open(path, "rb") as f:
        raw = f.read()
    stream, info = container.unpack(raw)
    rebuilt = container.pack(stream, info)
    return {
        "file": path,
        "bytes": len(raw),
        "repack_identical": rebuilt == raw,
        "format": f"0x{info.format:X}",
        "archive_version": f"0x{info.archive_version:X}",
    }


TOOLS = {
    "hmi_open": {
        "fn": tool_open,
        "description": "打开威纶通 EasyBuilder Pro 工程（.cmtp/.emtp），返回容器信息。file 为绝对路径。",
        "schema": {
            "type": "object",
            "properties": {"file": {"type": "string", "description": "工程文件绝对路径"}},
            "required": ["file"],
        },
    },
    "hmi_find_widgets": {
        "fn": tool_find,
        "description": "按控件描述（支持部分文字）或标签/地址查找控件，返回类型、各地址槽、范围上下限与可改字段。",
        "schema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "工程路径，省略则用已打开的工程"},
                "description": {"type": "string", "description": "控件描述（可只给一部分）"},
                "tag": {"type": "string", "description": "按标签/地址反查"},
                "part_type": {"type": "string", "description": "控件类型码，如 0x1D(数值输入) 0x1E(数值显示)"},
                "limit": {"type": "integer", "description": "最多返回数量，默认 100"},
            },
        },
    },
    "hmi_set_widgets": {
        "fn": tool_set,
        "description": "批量修改控件字段：标签地址(tag)、范围上下限(limits=[设备下限,设备上限,输入下限,输入上限])、描述(new_description)、设备名(device)，或任意字段(fields)。",
        "schema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "工程路径，省略则用已打开工程"},
                "items": {
                    "type": "array",
                    "description": "修改项列表",
                    "items": {
                        "type": "object",
                        "properties": {
                            "description": {"type": "string"},
                            "index": {"type": "integer", "description": "同描述命中多个时指定第几个"},
                            "slot": {"type": "integer", "description": "改哪个地址槽（0-5），默认自动"},
                            "tag": {"type": "string", "description": "新的标签/地址"},
                            "limits": {"type": "array", "items": {"type": "number"}},
                            "new_description": {"type": "string"},
                            "device": {"type": "string"},
                            "device_slot": {"type": "integer"},
                            "fields": {"type": "object", "description": "任意字段名 -> 值"},
                        },
                        "required": ["description"],
                    },
                },
            },
            "required": ["items"],
        },
    },
    "hmi_apply_csv": {
        "fn": tool_apply_csv,
        "description": "按 CSV 批量改。列名：描述,标签,设备下限,设备上限,输入下限,输入上限,新描述（缺列可省）。",
        "schema": {
            "type": "object",
            "properties": {
                "file": {"type": "string"},
                "csv_path": {"type": "string", "description": "CSV 绝对路径（UTF-8）"},
            },
            "required": ["csv_path"],
        },
    },
    "hmi_save": {
        "fn": tool_save,
        "description": "把当前修改保存为新工程文件，写盘前自动逐字段校验；不允许覆盖原文件。",
        "schema": {
            "type": "object",
            "properties": {
                "file": {"type": "string"},
                "out_path": {"type": "string", "description": "输出文件绝对路径（新文件）"},
            },
            "required": ["out_path"],
        },
    },
    "hmi_verify": {
        "fn": tool_verify,
        "description": "只读自检：解析→重新打包→与原始文件字节比对，确认容器加解密无偏差。",
        "schema": {
            "type": "object",
            "properties": {"file": {"type": "string"}},
            "required": ["file"],
        },
    },
}


# --------------------------------------------------------------------------
# stdio JSON-RPC
# --------------------------------------------------------------------------


def _send(payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    out = sys.stdout.buffer
    out.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii"))
    out.write(body)
    out.flush()


def _read() -> dict | None:
    stream = sys.stdin.buffer
    line = stream.readline()
    if not line:
        return None
    if line.lower().startswith(b"content-length:"):
        length = int(line.split(b":", 1)[1].strip())
        while True:
            header = stream.readline()
            if header in (b"\r\n", b"\n", b""):
                break
        body = stream.read(length)
        return json.loads(body) if body else None
    text = line.strip()
    return json.loads(text) if text else None


def _result(msg_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def main() -> int:
    while True:
        try:
            msg = _read()
        except Exception as exc:  # 帧损坏
            _send(_error(None, -32700, f"解析失败: {exc}"))
            continue
        if msg is None:
            return 0
        method = msg.get("method")
        msg_id = msg.get("id")
        params = msg.get("params") or {}

        try:
            if method == "initialize":
                _send(_result(msg_id, {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                }))
            elif method in ("notifications/initialized", "initialized"):
                continue
            elif method == "ping":
                _send(_result(msg_id, {}))
            elif method == "tools/list":
                _send(_result(msg_id, {
                    "tools": [
                        {"name": name, "description": spec["description"], "inputSchema": spec["schema"]}
                        for name, spec in TOOLS.items()
                    ]
                }))
            elif method == "tools/call":
                name = params.get("name")
                args = params.get("arguments") or {}
                spec = TOOLS.get(name)
                if spec is None:
                    _send(_error(msg_id, -32601, f"未知工具: {name}"))
                    continue
                try:
                    data = spec["fn"](args)
                    text = json.dumps(data, ensure_ascii=False, indent=2)
                    _send(_result(msg_id, {"content": [{"type": "text", "text": text}], "isError": False}))
                except (DocumentError, KeyError, ValueError) as exc:
                    _send(_result(msg_id, {
                        "content": [{"type": "text", "text": f"错误: {exc}"}],
                        "isError": True,
                    }))
            elif msg_id is not None:
                _send(_error(msg_id, -32601, f"未知方法: {method}"))
        except Exception as exc:  # 兜底，避免服务进程退出
            if msg_id is not None:
                _send(_error(msg_id, -32603, f"内部错误: {type(exc).__name__}: {exc}"))


if __name__ == "__main__":
    raise SystemExit(main())
