#!/usr/bin/env python3
"""Pin the stock TT 2.61 command-12 upload and post-commit refresh path."""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

from amplifi_loader_elements import parse_primary_elements


IMAGE_SHA256 = "4dea73f72484daa60f866cb672e6bef61e2b104105b2f4106ea1f4145ee10abf"
VENEER = bytes.fromhex("01b40248844601bc604700bf79640810")
UPLOAD_WRAPPER = bytes.fromhex(
    "b0f1ff3f70b504460e46154601d18ff755fe204631462a468ff7ccfd002803db"
    "bde87040fff748bf70bd"
)
STORE_RECEIVER = bytes.fromhex(
    "b0f1ff3f73b5044609d0632820d8144b09301d68ac4203d164251d6000e00020"
    "402300930f4b6df06cfe064698b16df093fe054630466df00fff002d0ddbb4f1f"
    "f3f0ad1204602b0bde87040fff7cabf6ff0020501e04ff0ff35284602b070bd04"
    "6401108c720010"
)


def primary_slice(image: bytes, start: int, expected: bytes) -> bytes:
    for element in parse_primary_elements(image):
        end = start + len(expected)
        if element.destination <= start and end <= element.runtime_end:
            offset = element.data_offset + start - element.destination
            return image[offset : offset + len(expected)]
    raise ValueError(f"runtime address 0x{start:08x} is not in a primary element")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    path = root / "evidence/derived/firmware/phase10/agent-loader-v2-candidate/rollback-image-00.bin"
    image = path.read_bytes()
    assert hashlib.sha256(image).hexdigest() == IMAGE_SHA256

    primary_end = struct.unpack_from("<I", image, 4)[0]
    secondary_base = struct.unpack_from("<I", image, 0x2C)[0]
    veneer_offset = primary_end + 0x14011238 - secondary_base
    assert image[veneer_offset : veneer_offset + len(VENEER)] == VENEER
    # The veneer literal is Thumb 0x10086479.
    assert struct.unpack_from("<I", VENEER, 12)[0] == 0x10086479

    assert primary_slice(image, 0x10086478, UPLOAD_WRAPPER) == UPLOAD_WRAPPER
    assert primary_slice(image, 0x1001602C, STORE_RECEIVER) == STORE_RECEIVER

    # Wrapper calls the bounded store receiver then, only on nonnegative return,
    # tail-calls the normal preset/UI refresh routine at 0x10086330.
    assert UPLOAD_WRAPPER[24:28] == bytes.fromhex("8ff7ccfd")
    assert UPLOAD_WRAPPER[36:40] == bytes.fromhex("fff748bf")
    # Receiver enforces sentinel/0..99, adds the stock internal +9 mapping,
    # constructs a 64-byte-unit source stream, runs it, and closes it.
    assert bytes.fromhex("632820d8") in STORE_RECEIVER
    assert bytes.fromhex("0930") in STORE_RECEIVER
    assert bytes.fromhex("40230093") in STORE_RECEIVER

    print("stock_upload_path_verified=true")
    print("command12_veneer=0x14011239")
    print("upload_wrapper=0x10086479")
    print("store_receiver=0x1001602d")
    print("post_commit_refresh=0x10086331")
    print("logical_index_bound=0..99")
    print("stream_unit_bytes=64")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
