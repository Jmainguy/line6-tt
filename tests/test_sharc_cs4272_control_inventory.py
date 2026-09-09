from pathlib import Path
import struct
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from analyze_firmware_corpus import sharc_boot_stream  # noqa: E402
from sharc_cs4272_control_inventory import STOCK_SHA256, inventory  # noqa: E402


IMAGE = ROOT / "evidence/derived/versions/2.61.00/l6ia/image-04-decoded.bin"


def test_stock_has_no_literal_candidate_register7_transactions() -> None:
    result = inventory(IMAGE.read_bytes())
    assert result["image_sha256"] == STOCK_SHA256
    assert result["present"] == []
    assert len(result["absent"]) == 12


def test_synthetic_l32_transaction_is_found_at_loader_address() -> None:
    image = bytearray(IMAGE.read_bytes())
    block = next(
        block
        for stream in sharc_boot_stream(image)["streams"]
        for block in stream["blocks"]
        if block["name"] == "INIT_L32" and block["word_count"]
    )
    payload = block["header_offset"] + 12
    struct.pack_into(">I", image, payload, 0xA5200713)
    result = inventory(bytes(image), require_stock=False)
    hit = result["hits"]["spi_reg7_loop_cpen_pdn"]
    assert hit == [{
        "space": "INIT_L32 low24",
        "address": block["target"],
        "container": "0xa5200713",
    }]


def test_non_stock_is_rejected_by_default() -> None:
    image = bytearray(IMAGE.read_bytes())
    image[-1] ^= 1
    try:
        inventory(bytes(image))
    except ValueError as error:
        assert str(error) == "expected exact stock SHARC image 4"
    else:
        raise AssertionError("modified image accepted")
