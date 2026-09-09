#!/usr/bin/env python3
"""Extend image 0's first resident load element with the read-only monitor."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import subprocess
import zlib

from amplifi_firmware import refresh_checksums, validate_image
from amplifi_loader_elements import parse_primary_elements
from l6ia_inventory import Archive, replace_decoded_image_resized, reverse_words
from tmf_inventory import parse_chunks, replace_uncompressed_data


STOCK_TMF = Path("/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf")
STOCK_TMF_SHA256 = "0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4"
BUILD = Path("evidence/derived/firmware/phase3/primary-tail-build")
OUTPUT = Path("evidence/derived/firmware/phase3/primary-tail-candidate")
ARTIFACT = OUTPUT / "ToneMatchDesktop_v2_61_00_phase3-primary-tail-monitor.tmf"
HOOK_ADDRESS = 0x1000B97C
STOCK_ELEMENT_END = 0x10016B1C
PAYLOAD_ADDRESS = 0x1001731C
RESERVED_STACK_BYTES = PAYLOAD_ADDRESS - STOCK_ELEMENT_END
SRAM_END = 0x10018000
EXPECTED_HOOK = bytes.fromhex("012e10d1")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unpack_tmf(tmf: bytes) -> bytes:
    chunks = [entry for entry in parse_chunks(tmf) if entry[0] == b"data"]
    if len(chunks) != 1:
        raise ValueError("expected one TMF data chunk")
    _, _, start, size = chunks[0]
    return zlib.decompress(tmf[start : start + size])


def build() -> dict[str, object]:
    repo = Path(__file__).resolve().parent.parent
    subprocess.run([str(repo / "tools/build_phase3_primary_tail_monitor.sh")], check=True)
    hook = (repo / BUILD / "hook.bin").read_bytes()
    payload = (repo / BUILD / "payload.bin").read_bytes()
    if len(hook) != 4 or len(payload) != 596:
        raise ValueError(f"unexpected linked sizes hook={len(hook)} payload={len(payload)}")
    if PAYLOAD_ADDRESS + len(payload) > SRAM_END:
        raise ValueError("payload exceeds the remaining local SRAM")

    stock_tmf = STOCK_TMF.read_bytes()
    if sha256(stock_tmf) != STOCK_TMF_SHA256:
        raise ValueError("stock TMF hash mismatch")
    stock_archive = unpack_tmf(stock_tmf)
    archive = Archive.parse(stock_archive)
    image = archive.images[0]
    stock = reverse_words(stock_archive[image.payload_offset:image.payload_offset + image.payload_length])
    validate_image(stock)
    old_primary_end = struct.unpack_from("<I", stock, 4)[0]
    elements = parse_primary_elements(stock)
    first = elements[0]
    if first.runtime_end != STOCK_ELEMENT_END:
        raise ValueError(f"unexpected first-element tail 0x{first.runtime_end:08x}")
    hook_offset = first.file_offset_for_runtime(HOOK_ADDRESS)
    if stock[hook_offset:hook_offset + 4] != EXPECTED_HOOK:
        raise ValueError("stock dispatcher bytes mismatch")

    insertion = first.data_end
    extension = bytes(RESERVED_STACK_BYTES) + payload
    candidate = bytearray(stock[:insertion] + extension + stock[insertion:])
    candidate[hook_offset:hook_offset + 4] = hook
    struct.pack_into("<I", candidate, first.descriptor_offset, first.length + len(extension))
    struct.pack_into("<I", candidate, first.descriptor_offset + 8, first.next_offset + len(extension))
    for element in elements[1:]:
        moved_descriptor = element.descriptor_offset + len(extension)
        struct.pack_into("<I", candidate, moved_descriptor + 8, element.next_offset + len(extension))
    new_primary_end = old_primary_end + len(extension)
    struct.pack_into("<I", candidate, 4, new_primary_end)
    # The secondary payload itself and its length remain unchanged; only its file
    # offset moves because the primary loader object now occupies all 96 KiB.
    candidate = bytearray(refresh_checksums(bytes(candidate)))
    validate_image(candidate)
    candidate_elements = parse_primary_elements(candidate)
    if struct.unpack_from("<I", candidate, 4)[0] != new_primary_end:
        raise AssertionError("primary split was not retained")
    if candidate[new_primary_end:] != stock[old_primary_end:]:
        raise AssertionError("secondary payload changed")
    if candidate_elements[0].runtime_end != PAYLOAD_ADDRESS + len(payload):
        raise AssertionError("first resident load element was not extended by the payload")
    for old_element, new_element in zip(elements[1:], candidate_elements[1:], strict=True):
        if (old_element.length, old_element.destination) != (new_element.length, new_element.destination):
            raise AssertionError("protected load-element geometry changed")
        if (candidate[new_element.data_offset:new_element.data_end] !=
                stock[old_element.data_offset:old_element.data_end]):
            raise AssertionError("protected load-element data changed")

    rebuilt_archive = replace_decoded_image_resized(stock_archive, 0, bytes(candidate))
    candidate_tmf = replace_uncompressed_data(stock_tmf, rebuilt_archive)
    reparsed_data = unpack_tmf(candidate_tmf)
    reparsed = Archive.parse(reparsed_data)
    preserved: list[dict[str, object]] = []
    for old, new in zip(archive.images[1:], reparsed.images[1:], strict=True):
        old_bytes = reverse_words(stock_archive[old.payload_offset:old.payload_offset + old.payload_length])
        new_bytes = reverse_words(reparsed_data[new.payload_offset:new.payload_offset + new.payload_length])
        if old_bytes != new_bytes:
            raise AssertionError(f"protected image {old.image_id} changed")
        preserved.append({"image_id": old.image_id, "sha256": sha256(old_bytes), "bytes": len(old_bytes)})

    OUTPUT.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_bytes(candidate_tmf)
    (OUTPUT / "image-00-stock-decoded.bin").write_bytes(stock)
    (OUTPUT / "image-00-candidate-decoded.bin").write_bytes(candidate)
    manifest: dict[str, object] = {
        "format": "line6-tt-phase3-element-aware-monitor",
        "stock_tmf_sha256": STOCK_TMF_SHA256,
        "candidate_tmf_sha256": sha256(candidate_tmf),
        "stock_image0_sha256": sha256(stock),
        "candidate_image0_sha256": sha256(candidate),
        "stock_image0_bytes": len(stock),
        "candidate_image0_bytes": len(candidate),
        "old_primary_end": old_primary_end,
        "new_primary_end": new_primary_end,
        "first_element_old_runtime_end": f"0x{STOCK_ELEMENT_END:08x}",
        "reserved_stack_and_guard_runtime": f"0x{STOCK_ELEMENT_END:08x}..0x{PAYLOAD_ADDRESS:08x}",
        "reserved_stack_and_guard_bytes": RESERVED_STACK_BYTES,
        "primary_sram_end": f"0x{SRAM_END:08x}",
        "secondary_payload_exact": True,
        "hook_runtime": f"0x{HOOK_ADDRESS:08x}..0x{HOOK_ADDRESS + 3:08x}",
        "payload_runtime": f"0x{PAYLOAD_ADDRESS:08x}..0x{PAYLOAD_ADDRESS + len(payload) - 1:08x}",
        "payload_bytes": len(payload),
        "remaining_primary_sram_bytes": SRAM_END - PAYLOAD_ADDRESS - len(payload),
        "stock_load_elements": [
            {
                "descriptor_offset": element.descriptor_offset,
                "length": element.length,
                "destination": f"0x{element.destination:08x}",
                "runtime_end": f"0x{element.runtime_end:08x}",
                "next_offset": element.next_offset,
                "data_sha256": sha256(stock[element.data_offset:element.data_end]),
            }
            for element in elements
        ],
        "candidate_load_elements": [
            {
                "descriptor_offset": element.descriptor_offset,
                "length": element.length,
                "destination": f"0x{element.destination:08x}",
                "runtime_end": f"0x{element.runtime_end:08x}",
                "next_offset": element.next_offset,
                "data_sha256": sha256(candidate[element.data_offset:element.data_end]),
            }
            for element in candidate_elements
        ],
        "protected_images": preserved,
        "decoded_changes": [
            {
                "purpose": "increase primary loader split by payload size",
                "offset": 4,
                "bytes": 4,
                "old_hex": stock[4:8].hex(),
                "new_hex": candidate[4:8].hex(),
            },
            {
                "purpose": "refresh primary CRC32",
                "offset": 8,
                "bytes": 4,
                "old_hex": stock[8:12].hex(),
                "new_hex": candidate[8:12].hex(),
            },
            {
                "purpose": "direct request dispatcher branch",
                "offset": hook_offset,
                "bytes": len(hook),
                "old_hex": stock[hook_offset:hook_offset + len(hook)].hex(),
                "new_hex": candidate[hook_offset:hook_offset + len(hook)].hex(),
            },
            {
                "purpose": "reserve stock stack/guard then extend first resident load element with monitor",
                "offset": insertion,
                "bytes": len(extension),
                "old_hex": "",
                "new_sha256": sha256(extension),
            },
        ],
        "rollback": "Restore stock slot 0 and stock companions 2/3 with full readback.",
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    build()
