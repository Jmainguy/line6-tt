#!/usr/bin/env python3
"""Build the element-aware MainCode candidate containing slot bridge v3."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import zlib

from amplifi_firmware import refresh_checksums, validate_image
from amplifi_loader_elements import parse_primary_elements
from l6ia_inventory import Archive, replace_decoded_image_resized, reverse_words
from tmf_inventory import parse_chunks, replace_uncompressed_data
from stock_startup_ranges import analyze as startup_ranges, conflicts as startup_conflicts

STOCK = Path("/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf")
STOCK_SHA = "0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4"
BUILD = Path(os.environ.get("TT_BRIDGE_BUILD_DIR", "evidence/derived/firmware/phase6/slot-bridge-build"))
OUTPUT = Path(os.environ.get("TT_BRIDGE_CANDIDATE_DIR", "evidence/derived/firmware/phase6/slot-bridge-candidate"))
ARTIFACT = OUTPUT / "ToneMatchDesktop_v2_61_00_slot-bridge-v3.tmf"
HOOK_ADDRESS = 0x1000B97C
STOCK_END = 0x10016B1C
PAYLOAD_ADDRESS = 0x1001731C
SRAM_END = 0x10018000
EXPECTED_HOOK = bytes.fromhex("012e10d1")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unpack(tmf: bytes) -> bytes:
    chunks = [x for x in parse_chunks(tmf) if x[0] == b"data"]
    if len(chunks) != 1:
        raise ValueError("expected one TMF data chunk")
    return zlib.decompress(tmf[chunks[0][2] : chunks[0][2] + chunks[0][3]])


def build() -> dict[str, object]:
    repo = Path(__file__).resolve().parent.parent
    subprocess.run([str(repo / "tools/build_phase6_slot_bridge.sh")], check=True)
    hook = (repo / BUILD / "hook.bin").read_bytes()
    payload = (repo / BUILD / "payload.bin").read_bytes()
    if len(hook) != 4 or PAYLOAD_ADDRESS + len(payload) > SRAM_END:
        raise ValueError("linked bridge does not fit its audited hook/SRAM envelope")
    stock_tmf = STOCK.read_bytes()
    if sha(stock_tmf) != STOCK_SHA:
        raise ValueError("stock TMF hash mismatch")
    archive_data = unpack(stock_tmf)
    archive = Archive.parse(archive_data)
    image = archive.images[0]
    stock = reverse_words(archive_data[image.payload_offset:image.payload_offset + image.payload_length])
    validate_image(stock)
    overlap = startup_conflicts(startup_ranges(stock), PAYLOAD_ADDRESS, len(payload))
    if overlap:
        raise ValueError(f"bridge payload overlaps stock startup reservations: {overlap}")
    elements = parse_primary_elements(stock)
    first = elements[0]
    if first.runtime_end != STOCK_END:
        raise ValueError("unexpected first resident element end")
    hook_offset = first.file_offset_for_runtime(HOOK_ADDRESS)
    if stock[hook_offset:hook_offset + 4] != EXPECTED_HOOK:
        raise ValueError("stock request dispatcher mismatch")
    reserve = PAYLOAD_ADDRESS - STOCK_END
    extension = bytes(reserve) + payload
    insertion = first.data_end
    candidate = bytearray(stock[:insertion] + extension + stock[insertion:])
    candidate[hook_offset:hook_offset + 4] = hook
    struct.pack_into("<I", candidate, first.descriptor_offset, first.length + len(extension))
    struct.pack_into("<I", candidate, first.descriptor_offset + 8, first.next_offset + len(extension))
    for element in elements[1:]:
        struct.pack_into("<I", candidate, element.descriptor_offset + len(extension) + 8,
                         element.next_offset + len(extension))
    old_split = struct.unpack_from("<I", stock, 4)[0]
    new_split = old_split + len(extension)
    struct.pack_into("<I", candidate, 4, new_split)
    candidate = bytearray(refresh_checksums(bytes(candidate)))
    validate_image(candidate)
    new_elements = parse_primary_elements(candidate)
    if new_elements[0].runtime_end != PAYLOAD_ADDRESS + len(payload):
        raise AssertionError("bridge runtime placement mismatch")
    if candidate[new_split:] != stock[old_split:]:
        raise AssertionError("secondary image changed")
    for old, new in zip(elements[1:], new_elements[1:], strict=True):
        before = stock[old.data_offset:old.data_end]
        after = candidate[new.data_offset:new.data_end]
        differences = [i for i, pair in enumerate(zip(before, after, strict=True)) if pair[0] != pair[1]]
        if differences:
            raise AssertionError("protected resident element changed")
    rebuilt = replace_decoded_image_resized(archive_data, 0, bytes(candidate))
    tmf = replace_uncompressed_data(stock_tmf, rebuilt)
    reparsed = Archive.parse(unpack(tmf))
    for old, new in zip(archive.images[1:], reparsed.images[1:], strict=True):
        left = reverse_words(archive_data[old.payload_offset:old.payload_offset + old.payload_length])
        data = unpack(tmf)
        right = reverse_words(data[new.payload_offset:new.payload_offset + new.payload_length])
        if left != right:
            raise AssertionError(f"protected image {old.image_id} changed")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_bytes(tmf)
    (OUTPUT / "image-00-decoded.bin").write_bytes(candidate)
    manifest = {
        "format": "line6-tt-slot-bridge-v3-candidate",
        "candidate_tmf_sha256": sha(tmf),
        "candidate_image0_sha256": sha(candidate),
        "payload_bytes": len(payload),
        "payload_runtime": f"0x{PAYLOAD_ADDRESS:08x}..0x{PAYLOAD_ADDRESS + len(payload) - 1:08x}",
        "remaining_sram_bytes": SRAM_END - PAYLOAD_ADDRESS - len(payload),
        "task_snapshot_enabled": os.environ.get("TT_TASK_SNAPSHOT_EXPERIMENT", "0") == "1",
        "flash_metadata_enabled": os.environ.get("TT_FLASH_METADATA_EXPERIMENT", "0") == "1",
        "flash_page_enabled": os.environ.get("TT_FLASH_PAGE_EXPERIMENT", "0") == "1",
        "ahb_word_enabled": os.environ.get("TT_AHB_WORD_EXPERIMENT", "0") == "1",
        "dsp_tx_override_enabled": os.environ.get("TT_DSP_TX_EXPERIMENT", "0") == "1",
        "secondary_payload_exact": True,
        "protected_images_1_through_9": True,
        "staging_sector": 0x50000,
        "active_maincode_sector": 0x40000,
        "disproven_editor_route_patch_present": False,
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    build()
