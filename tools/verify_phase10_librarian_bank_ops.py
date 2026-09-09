#!/usr/bin/env python3
"""Pin TT 2.61's stock 100-slot move and activation call paths."""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

from amplifi_loader_elements import parse_primary_elements


IMAGE_SHA256 = "4dea73f72484daa60f866cb672e6bef61e2b104105b2f4106ea1f4145ee10abf"
MOVE_VENEER = bytes.fromhex("01b40248844601bc604700bf5d5d0110")
ACTIVATE_VENEER = bytes.fromhex("01b40248844601bc604700bfa5640810")
MOVE = bytes.fromhex(
    "632808d8632906d8044b6422093009311a606ef096b86ff00200704704640110"
)
ACTIVATE = bytes.fromhex(
    "38b5044601f010fb8ff742fe051e15db20468ff7abfd051e10dbb4f1ff3f0ad0"
    "084b1a68944206d01c60074ba40801341c60064b1c60fff729ff054601f0fafa"
    "284638bdd4540010bc620110"
)
LOAD_SLOT = bytes.fromhex(
    "b0f1ff3f03d0632804d8093000e00020fff70abd6ff0020070470000"
)


def primary_slice(image: bytes, start: int, expected: bytes) -> bytes:
    for element in parse_primary_elements(image):
        end = start + len(expected)
        if element.destination <= start and end <= element.runtime_end:
            offset = element.data_offset + start - element.destination
            return image[offset : offset + len(expected)]
    raise ValueError(f"runtime address 0x{start:08x} is not in a primary element")


def secondary_slice(image: bytes, start: int, length: int) -> bytes:
    primary_end = struct.unpack_from("<I", image, 4)[0]
    secondary_base = struct.unpack_from("<I", image, 0x2C)[0]
    offset = primary_end + start - secondary_base
    return image[offset : offset + length]


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    path = root / "evidence/derived/firmware/phase10/agent-loader-v2-candidate/rollback-image-00.bin"
    image = path.read_bytes()
    assert hashlib.sha256(image).hexdigest() == IMAGE_SHA256

    assert secondary_slice(image, 0x140110F8, len(MOVE_VENEER)) == MOVE_VENEER
    assert secondary_slice(image, 0x140111B8, len(ACTIVATE_VENEER)) == ACTIVATE_VENEER
    assert struct.unpack_from("<I", MOVE_VENEER, 12)[0] == 0x10015D5D
    assert struct.unpack_from("<I", ACTIVATE_VENEER, 12)[0] == 0x100864A5
    assert primary_slice(image, 0x10015D5C, MOVE) == MOVE
    assert primary_slice(image, 0x100864A4, ACTIVATE) == ACTIVATE
    assert primary_slice(image, 0x10016010, LOAD_SLOT) == LOAD_SLOT

    # Move bounds both logical arguments to 0..99, adds the internal +9 to
    # each and fixes the object-store population at 100 before tail-calling.
    assert MOVE[:8] == bytes.fromhex("632808d8632906d8")
    assert bytes.fromhex("642209300931") in MOVE
    # Activation's subordinate slot loader accepts sentinel -1 or 0..99 and
    # applies the same +9 mapping. Its wrapper records the logical selection
    # and runs the normal preset/UI refresh path.
    assert bytes.fromhex("632804d80930") in LOAD_SLOT
    assert bytes.fromhex("b4f1ff3f") in ACTIVATE

    print("stock_bank_ops_verified=true")
    print("move_veneer=0x140110f9 move=0x10015d5d logical_bounds=0..99")
    print("activation_veneer=0x140111b9 activation=0x100864a5 logical_bounds=0..99")
    print("internal_store_index_adjustment=+9")
    print("store_population=100")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
