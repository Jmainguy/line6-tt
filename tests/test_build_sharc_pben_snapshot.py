import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_sharc_pben_snapshot import (  # noqa: E402
    COMMON_REPLY,
    HANDLER,
    build,
    pack_l48,
)
from analyze_firmware_corpus import sharc_boot_stream  # noqa: E402
from sharc_transport_markers import decode_selected, unpack_l48  # noqa: E402


IMAGE = ROOT / "evidence/derived/l6ia/image-04-decoded.bin"


def test_l48_packer_round_trips_every_initialized_block():
    data = IMAGE.read_bytes()
    for stream in sharc_boot_stream(data)["streams"]:
        for block in stream["blocks"]:
            if block["name"] != "INIT_L48":
                continue
            start = block["header_offset"] + 12
            stored = block["stored_payload_bytes"]
            payload = data[start : start + stored]
            assert pack_l48(unpack_l48(payload, block["word_count"])) == payload


def test_candidate_is_fixed_read_only_query_patch():
    stock = IMAGE.read_bytes()
    candidate, manifest = build(stock)
    assert len(candidate) == len(stock) == 169672
    assert manifest["same_size"] is True
    assert manifest["candidate_sha256"] == hashlib.sha256(candidate).hexdigest()
    assert set(manifest["selectors"]) == {"4", "5", "6", "7"}
    assert [manifest["selectors"][str(selector)]["register"]
            for selector in range(4, 8)] == list(range(0x2478, 0x247C))

    # initialized_maps deliberately pins stock SHA, so parse the candidate
    # through the same loader grammar here.
    pm = {}
    dm = {}
    for stream in sharc_boot_stream(candidate)["streams"]:
        for block in stream["blocks"]:
            start = block["header_offset"] + 12
            if block["name"] == "INIT_L48":
                words = unpack_l48(
                    candidate[start : start + block["stored_payload_bytes"]],
                    block["word_count"],
                )
                pm.update((block["target"] + index, word)
                          for index, word in enumerate(words))
            elif block["name"] == "INIT_L32":
                for index in range(block["word_count"]):
                    offset = start + index * 4
                    dm[block["target"] + index] = int.from_bytes(
                        candidate[offset : offset + 4], "big")

    assert [dm[0xB7337 + index] for index in range(3, 7)] == [HANDLER] * 4
    assert dm[0xB7342] == COMMON_REPLY
    decoded = [decode_selected(pm[HANDLER + index], HANDLER + index)
               for index in range(6)]
    assert (decoded[0]["source_ureg_name"], decoded[0]["destination_ureg_name"]) == (
        "M4", "I4")
    assert (decoded[1]["source_index"], decoded[1]["destination_index"],
            decoded[1]["immediate"]) == (4, 4, 0x2475)
    assert (decoded[2]["memory"], decoded[2]["direction"], decoded[2]["index"],
            decoded[2]["ureg_name"], decoded[2]["modifier"]) == (
        "DM", "read", 4, "I12", 0)
    assert (decoded[3]["branch"], decoded[3]["target"], decoded[3]["delayed"]) == (
        "jump", COMMON_REPLY, True)
    assert (decoded[4]["memory"], decoded[4]["direction"],
            decoded[4]["ureg_name"]) == ("DM", "write", "I12")
    assert (decoded[5]["source_ureg_name"], decoded[5]["destination_ureg_name"]) == (
        "M6", "R2")

    # Every difference must be confined to the six-word PM host or five query
    # table entries; rebuilding the candidate is deterministic.
    candidate2, manifest2 = build(stock)
    assert candidate2 == candidate
    assert manifest2 == manifest
    assert manifest["changed_byte_count"] <= 64


def test_modified_stock_is_rejected():
    data = bytearray(IMAGE.read_bytes())
    data[-1] ^= 1
    with pytest.raises(ValueError, match="pinned"):
        build(bytes(data))
