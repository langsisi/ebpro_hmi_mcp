"""容器层验证：解密 -> 去填充 -> 重新打包，要求与原始文件字节完全一致。"""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ebpro_hmi import container


def main(path: str) -> None:
    raw = Path(path).read_bytes()
    print(f"文件大小      : {len(raw):,}")
    print(f"SHA256        : {hashlib.sha256(raw).hexdigest()}")

    info = container.parse_header(raw)
    print(f"format        : 0x{info.format:X}")
    print(f"format2       : 0x{info.format2:X}")
    print(f"version       : {info.version}")
    print(f"archive_ver   : 0x{info.archive_version:X} ({info.archive_version})")
    print(f"header_len    : {info.header_len}")
    print(f"blob_len      : {info.blob_len:,}")
    print(f"encrypted     : {info.encrypted}")

    stream, info = container.unpack(raw)
    print(f"明文流长度    : {len(stream):,}")
    print(f"明文流前 32B  : {stream[:32].hex(' ')}")

    rebuilt = container.pack(stream, info)
    same = rebuilt == raw
    print(f"重新打包大小  : {len(rebuilt):,}")
    print(f"字节完全一致  : {same}")
    if not same:
        for i, (a, b) in enumerate(zip(rebuilt, raw)):
            if a != b:
                print(f"首个差异位置  : {i} (0x{i:X}) rebuilt={a:02X} raw={b:02X}")
                break
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else r"E:\Cowain\项目文件夹\2026项目\3558\烤箱HMI-V1.18.2.cmtp")
