"""EasyBuilder Pro (.emtp/.cmtp) 容器层。

容器结构:
    <u32 format>                      文件格式码
    b"\\xff\\xfe\\xff"                 魔数
    <u8 ver_len>                     版本字符串字符数
    <utf-16-le version>              版本字符串, 2*ver_len 字节
    <u32 format2>                    次格式码
    <u32 blob_len>                   加密块长度 (仅 format >= 0xEC)
    <blob>                           AES-128-ECB 密文 (仅 format >= 0xEC), 否则为明文

明文在打包前按 EBPro 规则填充: 追加 0x54('T') 再补 0x00 到 16 字节对齐。
"""

from __future__ import annotations

import ctypes
import struct
from ctypes import wintypes
from dataclasses import dataclass

AES_KEY = b"F9FC048E41F94047"
TAIL_MARKER = 0x54
MAGIC = b"\xff\xfe\xff"
ENCRYPTED_MIN_FORMAT = 0xEC


class ContainerError(ValueError):
    pass


# --------------------------------------------------------------------------
# AES-128-ECB (Windows CNG / BCrypt, 无第三方依赖)
# --------------------------------------------------------------------------

_BCRYPT = ctypes.WinDLL("bcrypt")

_BCRYPT_USE_SYSTEM_PREFERRED_RNG = 0x00000002
_BCRYPT_CHAIN_MODE_ECB = "ChainingModeECB"


def _nt(status: int, what: str) -> None:
    if status != 0:
        raise ContainerError(f"BCrypt {what} failed: 0x{status & 0xFFFFFFFF:08X}")


class _AesEcb:
    def __init__(self, key: bytes) -> None:
        self._alg = ctypes.c_void_p()
        self._key = ctypes.c_void_p()
        _nt(_BCRYPT.BCryptOpenAlgorithmProvider(ctypes.byref(self._alg), "AES", None, 0), "OpenAlgorithmProvider")
        mode = _BCRYPT_CHAIN_MODE_ECB.encode("utf-16-le")
        _nt(
            _BCRYPT.BCryptSetProperty(
                self._alg,
                "ChainingMode",
                mode,
                len(mode),
                0,
            ),
            "SetProperty(ChainingMode)",
        )
        obj_len = wintypes.ULONG()
        got = wintypes.ULONG()
        _nt(
            _BCRYPT.BCryptGetProperty(
                self._alg, "ObjectLength", ctypes.byref(obj_len), ctypes.sizeof(obj_len), ctypes.byref(got), 0
            ),
            "GetProperty(ObjectLength)",
        )
        _nt(
            _BCRYPT.BCryptGenerateSymmetricKey(
                self._alg,
                ctypes.byref(self._key),
                None,
                0,
                key,
                len(key),
                0,
            ),
            "GenerateSymmetricKey",
        )

    def _run(self, data: bytes, encrypt: bool) -> bytes:
        if len(data) % 16:
            raise ContainerError(f"数据长度不是 16 字节整数倍: {len(data)}")
        if not data:
            return b""
        buf = ctypes.create_string_buffer(data, len(data))
        out = ctypes.create_string_buffer(len(data))
        done = wintypes.ULONG()
        fn = _BCRYPT.BCryptEncrypt if encrypt else _BCRYPT.BCryptDecrypt
        _nt(
            fn(
                self._key,
                buf,
                len(data),
                None,
                None,
                0,
                out,
                len(data),
                ctypes.byref(done),
                0,
            ),
            "BCryptEncrypt" if encrypt else "BCryptDecrypt",
        )
        return out.raw[: done.value]

    def encrypt(self, data: bytes) -> bytes:
        return self._run(data, True)

    def decrypt(self, data: bytes) -> bytes:
        return self._run(data, False)

    def __del__(self) -> None:
        try:
            if self._key:
                _BCRYPT.BCryptDestroyKey(self._key)
            if self._alg:
                _BCRYPT.BCryptCloseAlgorithmProvider(self._alg, 0)
        except Exception:
            pass


# --------------------------------------------------------------------------
# 容器头
# --------------------------------------------------------------------------


@dataclass
class ContainerInfo:
    format: int
    format2: int
    version: str
    header_len: int
    blob_len: int
    encrypted: bool
    archive_version: int

    @property
    def raw_header(self) -> bytes:
        ver = self.version.encode("utf-16-le")
        head = struct.pack("<I", self.format) + MAGIC + bytes([len(ver) // 2]) + ver + struct.pack("<I", self.format2)
        if self.encrypted:
            head += struct.pack("<I", self.blob_len)
        return head


def compute_archive_version(fmt: int, fmt2: int) -> int:
    """EBPro sub_1C10CE0 的版本归一化规则。"""
    if 60 <= fmt <= 64:
        return 43
    if fmt == 316 and fmt2 == 334:
        return 335
    return fmt


def parse_header(data: bytes) -> ContainerInfo:
    if len(data) < 12:
        raise ContainerError(f"容器过短: {len(data)}")
    fmt = struct.unpack_from("<I", data, 0)[0]
    if data[4:7] != MAGIC:
        raise ContainerError(f"魔数错误 {data[4:8].hex()} (期望 fffeff<len>)")
    ver_chars = data[7]
    ver_end = 8 + 2 * ver_chars
    if ver_end + 4 > len(data):
        raise ContainerError("版本字符串被截断")
    version = data[8:ver_end].decode("utf-16-le")
    fmt2 = struct.unpack_from("<I", data, ver_end)[0]
    if fmt < ENCRYPTED_MIN_FORMAT:
        return ContainerInfo(fmt, fmt2, version, ver_end + 4, len(data) - (ver_end + 4), False,
                             compute_archive_version(fmt, fmt2))
    if ver_end + 8 > len(data):
        raise ContainerError("blob_len 被截断")
    blob_len = struct.unpack_from("<I", data, ver_end + 4)[0]
    return ContainerInfo(fmt, fmt2, version, ver_end + 8, blob_len, True,
                         compute_archive_version(fmt, fmt2))


# --------------------------------------------------------------------------
# 填充
# --------------------------------------------------------------------------


def pad_stream(stream: bytes) -> bytes:
    rem = (len(stream) + 1) % 16
    zeros = (16 - rem) % 16
    return stream + bytes([TAIL_MARKER]) + (b"\x00" * zeros)


def unpad_stream(padded: bytes) -> bytes:
    if not padded:
        return b""
    i = len(padded) - 1
    steps = 0
    while i >= 0 and padded[i] == 0x00 and steps < 15:
        i -= 1
        steps += 1
    if i >= 0 and padded[i] == TAIL_MARKER:
        return padded[:i]
    raise ContainerError(f"AES 尾部填充非法: 尾部 {padded[-16:].hex()}")


# --------------------------------------------------------------------------
# 对外接口
# --------------------------------------------------------------------------


def unpack(raw: bytes) -> tuple[bytes, ContainerInfo]:
    """解开 .emtp/.cmtp 字节, 返回 (未填充的 CArchive 流, 容器信息)。"""
    info = parse_header(raw)
    blob = raw[info.header_len:]
    if len(blob) != info.blob_len:
        raise ContainerError(f"blob_len={info.blob_len} 与实际 {len(blob)} 不符")
    if not info.encrypted:
        return blob, info
    padded = _AesEcb(AES_KEY).decrypt(blob)
    return unpad_stream(padded), info


def pack(stream: bytes, info: ContainerInfo) -> bytes:
    """把 CArchive 流按原容器参数打包回 .emtp/.cmtp 字节。"""
    if not info.encrypted:
        data = bytes(stream)
        out = info.raw_header + data
        return out
    padded = pad_stream(bytes(stream))
    out_info = ContainerInfo(
        info.format, info.format2, info.version, info.header_len, len(padded), True, info.archive_version
    )
    return out_info.raw_header + _AesEcb(AES_KEY).encrypt(padded)


def load_file(path: str) -> tuple[bytes, ContainerInfo]:
    with open(path, "rb") as f:
        return unpack(f.read())


def save_file(path: str, stream: bytes, info: ContainerInfo) -> None:
    with open(path, "wb") as f:
        f.write(pack(stream, info))
