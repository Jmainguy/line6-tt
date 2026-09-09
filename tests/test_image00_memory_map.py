from pathlib import Path
import struct
import sys
import zlib


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build_image00_memory_map import build  # noqa: E402


def make_image(destination: int, secondary_base: int) -> tuple[bytes, bytes, bytes]:
    primary = b"PRIMARY!"
    descriptor = 0x34
    data_offset = descriptor + 12
    primary_end = data_offset + len(primary)
    secondary = b"SECONDARY"
    image = bytearray(primary_end) + secondary
    struct.pack_into("<I", image, 0, 0x230B0C5E)
    struct.pack_into("<I", image, 4, primary_end)
    struct.pack_into("<I", image, 0x0C, 2)
    struct.pack_into("<I", image, 0x10, 1)
    struct.pack_into("<I", image, 0x24, zlib.crc32(secondary) & 0xFFFFFFFF)
    struct.pack_into("<I", image, 0x28, len(secondary))
    struct.pack_into("<I", image, 0x2C, secondary_base)
    struct.pack_into("<III", image, descriptor, len(primary), destination, primary_end)
    image[data_offset:primary_end] = primary
    struct.pack_into("<I", image, 8, zlib.crc32(image[0x34:primary_end]) & 0xFFFFFFFF)
    return bytes(image), primary, secondary


def test_element_aware_sparse_runtime_map() -> None:
    destination = 0x10008EE0
    secondary_base = 0x14010000
    image, primary, secondary = make_image(destination, secondary_base)
    mapped, layout = build(image)
    assert layout["image_base"] == destination
    assert mapped[:len(primary)] == primary
    split = secondary_base - destination
    assert mapped[split:split + len(secondary)] == secondary
    assert layout["load_elements"][0]["runtime_end"] == destination + len(primary)


def test_real_image_zero_has_two_local_elements_and_one_ahb_element() -> None:
    image = Path("evidence/derived/versions/2.61.00/l6ia/image-00-decoded.bin").read_bytes()
    _mapped, layout = build(image)
    assert [(item["runtime_start"], item["runtime_end"]) for item in layout["load_elements"]] == [
        (0x10008EE0, 0x10016B1C),
        (0x10080000, 0x10089930),
    ]
    assert layout["excluded_high_elements"] == [{
        "descriptor_offset": 0x175B8,
        "runtime_start": 0x20001860,
        "runtime_end": 0x200020A3,
    }]
