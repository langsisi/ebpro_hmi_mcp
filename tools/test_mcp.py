"""冒烟测试：直接对 mcp_server.py 走 stdio JSON-RPC。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
PROJECT = r"E:\Cowain\项目文件夹\2026项目\3558\烤箱HMI-V1.18.2.cmtp"


def send(proc, obj) -> None:
    body = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    proc.stdin.write(body)
    proc.stdin.flush()


def recv(proc) -> dict:
    header = proc.stdout.readline().decode("ascii").strip()
    if not header.lower().startswith("content-length"):
        raise RuntimeError(f"帧头异常: {header!r}")
    length = int(header.split(":")[1])
    while True:
        line = proc.stdout.readline()
        if line in (b"\r\n", b"\n"):
            break
    return json.loads(proc.stdout.read(length))


def main() -> int:
    proc = subprocess.Popen(
        [PY, str(ROOT / "mcp_server.py")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=str(ROOT),
    )
    send(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    print("initialize:", recv(proc)["result"]["serverInfo"])

    send(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    tools = [t["name"] for t in recv(proc)["result"]["tools"]]
    print("tools:", tools)

    send(proc, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": "hmi_open", "arguments": {"file": PROJECT}}})
    res = recv(proc)["result"]["content"][0]["text"]
    print("hmi_open:", res.replace("\n", " ")[:160])

    send(proc, {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                "params": {"name": "hmi_find_widgets",
                           "arguments": {"description": "A腔3层1区腔内控制温度补偿输入"}}})
    print("hmi_find_widgets:", recv(proc)["result"]["content"][0]["text"][:400])

    send(proc, {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                "params": {"name": "hmi_set_widgets", "arguments": {"items": [
                    {"description": "A腔3层1区腔内控制温度补偿输入",
                     "limits": [-30, 30, 0, 9999]}
                ]}}})
    print("hmi_set_widgets:", recv(proc)["result"]["content"][0]["text"].replace("\n", " ")[:300])

    out = str(ROOT / "out" / "test_mcp.cmtp")
    send(proc, {"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                "params": {"name": "hmi_save", "arguments": {"out_path": out}}})
    print("hmi_save:", recv(proc)["result"]["content"][0]["text"].replace("\n", " ")[:300])

    proc.stdin.close()
    proc.terminate()
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if err.strip():
        print("stderr:", err[:800])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
