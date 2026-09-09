#!/usr/bin/env python3
"""Inventory an L6FF/TMF container and extract chunks without modifying input."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import struct
import zlib


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_chunks(raw: bytes) -> list[tuple[bytes, int, int, int]]:
    """Return (tag, header offset, payload offset, size) with strict bounds."""
    if len(raw) < 12 or raw[:4] != b"FORM" or raw[8:12] != b"L6FF":
        raise ValueError("not a FORM/L6FF container")
    declared = struct.unpack_from(">I", raw, 4)[0]
    if declared + 8 != len(raw):
        raise ValueError("FORM length mismatch")
    result = []
    offset = 12
    while offset < len(raw):
        if offset + 8 > len(raw):
            raise ValueError("truncated chunk header")
        tag = raw[offset : offset + 4]
        size = struct.unpack_from(">I", raw, offset + 4)[0]
        start, end = offset + 8, offset + 8 + size
        if end > len(raw):
            raise ValueError("chunk exceeds container")
        result.append((tag, offset, start, size))
        offset = end + (size & 1)
    return result


def replace_uncompressed_data(raw: bytes, decoded: bytes) -> bytes:
    """Rebuild a TMF around a replacement L6IA payload and refresh MD5/lengths."""
    chunks = parse_chunks(raw)
    entries = {tag: (offset, start, size) for tag, offset, start, size in chunks}
    if not {b"HEAD", b"dinf", b"data"} <= entries.keys():
        raise ValueError("required HEAD/dinf/data chunk is missing")
    _, data_start, data_size = entries[b"data"]
    old_decoded = zlib.decompress(raw[data_start : data_start + data_size])
    if decoded == old_decoded:
        return raw

    compressed = zlib.compress(decoded, 9)
    rebuilt = bytearray(raw[:data_start])
    struct.pack_into(">I", rebuilt, entries[b"data"][0] + 4, len(compressed))
    rebuilt.extend(compressed)
    if len(compressed) & 1:
        rebuilt.append(0)
    struct.pack_into(">I", rebuilt, 4, len(rebuilt) - 8)
    head_start = entries[b"HEAD"][1]
    struct.pack_into(">I", rebuilt, head_start + 16, len(decoded))
    rebuilt[head_start + 20 : head_start + 36] = hashlib.md5(decoded).digest()
    dinf_start = entries[b"dinf"][1]
    struct.pack_into(">I", rebuilt, dinf_start + 12, len(decoded))
    parse_chunks(bytes(rebuilt))
    return bytes(rebuilt)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=pathlib.Path)
    parser.add_argument("output", type=pathlib.Path)
    args = parser.parse_args()

    raw = args.input.read_bytes()
    try:
        parsed_chunks = parse_chunks(raw)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    args.output.mkdir(parents=True, exist_ok=True)
    chunks = []
    for raw_tag, offset, start, size in parsed_chunks:
        tag = raw_tag.decode("ascii", errors="replace")
        end = start + size
        payload = raw[start:end]
        chunk_path = args.output / f"{offset:08x}-{tag}.bin"
        chunk_path.write_bytes(payload)
        entry = {"tag": tag, "offset": offset, "size": size, "sha256": sha256(payload), "file": chunk_path.name}
        if tag == "data" and payload.startswith(b"\x78"):
            unpacked = zlib.decompress(payload)
            unpacked_path = args.output / "data-zlib-unpacked.bin"
            unpacked_path.write_bytes(unpacked)
            entry["zlib_unpacked"] = {
                "size": len(unpacked),
                "sha256": sha256(unpacked),
                "file": unpacked_path.name,
            }
        chunks.append(entry)

    manifest = {
        "input": str(args.input),
        "input_size": len(raw),
        "input_sha256": sha256(raw),
        "form_type": raw[8:12].decode("ascii", errors="replace"),
        "chunks": chunks,
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
