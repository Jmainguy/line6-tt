from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from analyze_resident_flash import analyze  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]


def test_comparative_dump_has_bootcode_and_two_related_banks() -> None:
    result = analyze(
        (ROOT / "evidence/reference/third-party/amplifi75-spi-dump.bin").read_bytes()
    )
    assert result["size"] == 0x80000
    assert result["vector"] == {
        "initial_sp": 0x10001B30,
        "reset_vector": 0x115,
        "thumb_reset": True,
    }
    assert result["boot_region"]["last_non_ff"] == 0x2A27
    assert result["boot_region"]["copyright_offset"] == 0x200
    assert result["bank_comparison"]["different_bytes"] == 179
    assert result["bank_comparison"]["last_difference"] == 0x1325
    assert result["bank_comparison"]["second_64k_identical"] is True
    assert all(item["all_ff"] for item in result["erased_ranges"])


def test_rejects_non_512k_input() -> None:
    try:
        analyze(b"\xff" * 16)
    except ValueError as error:
        assert "512-KiB" in str(error)
    else:
        raise AssertionError("short input was accepted")


def test_tt_main_and_recovery_secondary_regions_fit_the_two_spifi_banks() -> None:
    data = (ROOT / "evidence/reference/third-party/amplifi75-spi-dump.bin").read_bytes()
    version = ROOT / "evidence/derived/versions/2.61.00/l6ia"
    result = analyze(
        data,
        (version / "image-00-decoded.bin").read_bytes(),
        (version / "image-01-decoded.bin").read_bytes(),
    )["tt_packaged_spifi_correlation"]
    assert result["spifi_window_base"] == 0x14000000
    assert result["secondary_different_bytes"] == 31
    assert result["images"][0]["u6_offset_if_spifi_mapped"] == [0x10000, 0x2D004]
    assert result["images"][1]["u6_offset_if_spifi_mapped"] == [0x40000, 0x5D004]
    assert all(item["fits_comparative_bank"] for item in result["images"])


def test_comparative_sd_main_and_recovery_are_exact_spi_banks() -> None:
    data = (ROOT / "evidence/reference/third-party/amplifi75-spi-dump.bin").read_bytes()
    slots = ROOT / "evidence/reference/third-party/card-slots"
    result = analyze(
        data,
        comparative_main_slot=(slots / "slot-128m.bin").read_bytes(),
        comparative_recovery_slot=(slots / "slot-132m.bin").read_bytes(),
    )["comparative_sd_to_spi_correlation"]
    assert result["all_byte_identical"] is True
    assert [(item["flash_offset"], item["length"]) for item in result["images"]] == [
        (0x10000, 0x15560),
        (0x40000, 0x15560),
    ]
    assert all(
        item["sd_secondary_sha256"] == item["spi_range_sha256"]
        for item in result["images"]
    )
