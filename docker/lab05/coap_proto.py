"""
Implementasi ringkas protokol CoAP (RFC 7252) & Observe (RFC 7641)
menggunakan Python Standard Library untuk Lab-5 IoT.
"""

import os
import struct

COAP_VERSION = 1

# Message Types
TYPE_CON = 0
TYPE_NON = 1
TYPE_ACK = 2
TYPE_RST = 3

# Method & Response Codes: (class << 5) | detail
CODE_EMPTY = 0x00
CODE_GET = 0x01
CODE_POST = 0x02
CODE_PUT = 0x03
CODE_DELETE = 0x04

CODE_CREATED = 0x41       # 2.01
CODE_DELETED = 0x42       # 2.02
CODE_VALID = 0x43         # 2.03
CODE_CHANGED = 0x44       # 2.04
CODE_CONTENT = 0x45       # 2.05
CODE_BAD_REQUEST = 0x80   # 4.00
CODE_NOT_FOUND = 0x84     # 4.04
CODE_METHOD_NOT_ALLOWED = 0x85  # 4.05

# Option Numbers
OPT_OBSERVE = 6
OPT_URI_PATH = 11
OPT_CONTENT_FORMAT = 12

# Content Formats
CF_TEXT_PLAIN = 0
CF_LINK_FORMAT = 40
CF_JSON = 50


def format_code(code: int) -> str:
    cls = (code >> 5) & 0x07
    detail = code & 0x1F
    return f"{cls}.{detail:02d}"


def _encode_ext(val: int) -> tuple[int, bytes]:
    if val < 13:
        return val, b""
    if val < 269:
        return 13, struct.pack("!B", val - 13)
    return 14, struct.pack("!H", val - 269)


def _decode_ext(nibble: int, data: bytes, offset: int) -> tuple[int, int]:
    if nibble < 13:
        return nibble, offset
    if nibble == 13:
        return 13 + data[offset], offset + 1
    if nibble == 14:
        val = struct.unpack("!H", data[offset:offset + 2])[0]
        return 269 + val, offset + 2
    raise ValueError("Invalid CoAP option extended nibble 15")


def encode_uint(val: int) -> bytes:
    if val == 0:
        return b""
    length = (val.bit_length() + 7) // 8
    return val.to_bytes(length, "big")


def decode_uint(raw: bytes) -> int:
    return int.from_bytes(raw, "big") if raw else 0


def build_packet(
    msg_type: int,
    code: int,
    msg_id: int,
    token: bytes = b"",
    options: list[tuple[int, bytes]] | None = None,
    payload: bytes = b"",
) -> bytes:
    tkl = len(token)
    if tkl > 8:
        raise ValueError("Token length must be <= 8")
    first_byte = (COAP_VERSION << 6) | ((msg_type & 0x03) << 4) | tkl
    header = struct.pack("!BBH", first_byte, code & 0xFF, msg_id & 0xFFFF)
    parts = [header, token]

    if options:
        sorted_opts = sorted(options, key=lambda x: x[0])
        prev_opt = 0
        for opt_num, opt_val in sorted_opts:
            delta = opt_num - prev_opt
            prev_opt = opt_num
            d_nib, d_ext = _encode_ext(delta)
            l_nib, l_ext = _encode_ext(len(opt_val))
            parts.append(struct.pack("!B", (d_nib << 4) | l_nib))
            parts.append(d_ext)
            parts.append(l_ext)
            parts.append(opt_val)

    if payload:
        parts.append(b"\xFF")
        parts.append(payload)

    return b"".join(parts)


def parse_packet(data: bytes) -> dict:
    if len(data) < 4:
        raise ValueError("Packet too short for CoAP header")
    first_byte, code, msg_id = struct.unpack("!BBH", data[:4])
    ver = (first_byte >> 6) & 0x03
    if ver != COAP_VERSION:
        raise ValueError(f"Unsupported CoAP version: {ver}")
    msg_type = (first_byte >> 4) & 0x03
    tkl = first_byte & 0x0F
    offset = 4
    token = data[offset:offset + tkl]
    offset += tkl

    options: list[tuple[int, bytes]] = []
    cur_opt = 0
    payload = b""

    while offset < len(data):
        byte = data[offset]
        if byte == 0xFF:
            offset += 1
            payload = data[offset:]
            break
        offset += 1
        d_nib = (byte >> 4) & 0x0F
        l_nib = byte & 0x0F
        delta, offset = _decode_ext(d_nib, data, offset)
        length, offset = _decode_ext(l_nib, data, offset)
        cur_opt += delta
        opt_val = data[offset:offset + length]
        offset += length
        options.append((cur_opt, opt_val))

    uri_segments = [v.decode("utf-8", errors="replace") for k, v in options if k == OPT_URI_PATH]
    observe_vals = [decode_uint(v) for k, v in options if k == OPT_OBSERVE]
    cf_vals = [decode_uint(v) for k, v in options if k == OPT_CONTENT_FORMAT]

    return {
        "type": msg_type,
        "code": code,
        "code_str": format_code(code),
        "msg_id": msg_id,
        "token": token,
        "options": options,
        "path": "/" + "/".join(uri_segments) if uri_segments else "/",
        "observe": observe_vals[0] if observe_vals else None,
        "content_format": cf_vals[0] if cf_vals else None,
        "payload": payload,
    }


def make_uri_options(path: str) -> list[tuple[int, bytes]]:
    segs = [s for s in path.strip("/").split("/") if s]
    return [(OPT_URI_PATH, s.encode("utf-8")) for s in segs]


def random_token(n: int = 4) -> bytes:
    return os.urandom(n)
