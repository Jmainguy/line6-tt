#!/usr/bin/env python3
"""Produce reproducible structural evidence for AMPLIFi TT images 0 through 9."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import zlib

from amplifi_firmware import MAGIC as ARM_MAGIC, validate_image


VERSIONS = ("2.00.00", "2.10.00", "2.50.02", "2.61.00")
SHARC_TAGS = {
    0: ("FINAL_INIT", 0),
    1: ("ZERO_L32", 0),
    2: ("ZERO_L48", 0),
    3: ("ZERO_L16", 0),
    4: ("INIT_L32", 4),
    5: ("INIT_L48", 6),
    6: ("INIT_L16", 2),
}
ASCII = re.compile(rb"[ -~]{5,}")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def entropy(data: bytes) -> float:
    counts = Counter(data)
    length = len(data)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def string_inventory(data: bytes) -> dict[str, object]:
    strings = [(match.start(), match.group().decode("ascii")) for match in ASCII.finditer(data)]
    return {
        "count": len(strings),
        "first": [{"offset": offset, "value": value} for offset, value in strings[:32]],
    }


def arm_layout(image_id: int, data: bytes) -> dict[str, object]:
    validate_image(data)
    total_or_split, stored_primary_crc = struct.unpack_from("<II", data, 4)
    result: dict[str, object] = {
        "format": "line6-arm-loader",
        "entry": struct.unpack_from("<I", data, 0x14)[0],
        "stored_primary_crc32": stored_primary_crc,
        "primary_crc_valid": (
            zlib.crc32(data[0x34:total_or_split]) & 0xFFFFFFFF
        ) == stored_primary_crc,
    }
    if image_id < 2:
        primary_base = struct.unpack_from("<I", data, 0x18)[0]
        secondary_base = struct.unpack_from("<I", data, 0x2C)[0]
        result.update(
            {
                "layout": "split",
                "primary_file": [0x60, total_or_split],
                "primary_runtime": [primary_base, primary_base + total_or_split - 0x60],
                "secondary_file": [total_or_split, len(data)],
                "secondary_runtime": [secondary_base, secondary_base + len(data) - total_or_split],
                "stored_secondary_crc32": struct.unpack_from("<I", data, 0x24)[0],
            }
        )
    else:
        result.update(
            {
                "layout": "single-runtime-object",
                "runtime": [0x10080000, 0x10080000 + len(data)],
                "declared_length": total_or_split,
            }
        )
    return result


def parse_sharc_blocks(data: bytes, start: int) -> tuple[list[dict[str, object]], int]:
    if start < 0 or start > len(data):
        raise ValueError("SHARC stream start outside input")
    offset = start
    blocks: list[dict[str, object]] = []
    while offset + 12 <= len(data):
        header_offset = offset
        tag, count, address = struct.unpack_from(">III", data, offset)
        if tag not in SHARC_TAGS:
            raise ValueError(f"unknown SHARC tag {tag} at 0x{offset:x}")
        name, width = SHARC_TAGS[tag]
        offset += 12
        payload_bytes = count * width
        padded_bytes = (payload_bytes + 3) & ~3
        if tag == 5:
            padded_bytes = ((count + 1) & ~1) * 6
        if offset + padded_bytes > len(data):
            raise ValueError(f"truncated SHARC payload at 0x{header_offset:x}")
        blocks.append(
            {
                "header_offset": header_offset,
                "tag": tag,
                "name": name,
                "word_count": count,
                "target": address,
                "payload_bytes": payload_bytes,
                "stored_payload_bytes": padded_bytes,
            }
        )
        if tag == 0:
            return blocks, offset
        offset += padded_bytes
    raise ValueError("SHARC stream lacks complete FINAL_INIT header")


def sharc_boot_stream(data: bytes) -> dict[str, object]:
    # ADSP-21489 (ADSP-214xx family) binary loader streams contain the 0x600-byte default kernel,
    # followed by big-endian tag/count/address headers and padded block data.
    blocks, end = parse_sharc_blocks(data, 0x600)
    # L48 odd counts include an extra six-byte NOP. Treating that padding as
    # a header previously split this one stream into two false streams.
    return {
        "format": "adsp-21489-binary-loader",
        "default_boot_kernel_bytes": 0x600,
        "streams": [
            {"start": 0x600, "end": end, "blocks": blocks},
        ],
        "parsed_end": end,
        "final_init_tail_bytes": len(data) - end,
        "final_init_tail_is_256x48": len(data) - end == 0x600,
    }


def descriptor_bundle(data: bytes) -> dict[str, object]:
    fields = struct.unpack_from("<10I", data)
    return {
        "format": "line6-model-descriptor-bundle",
        "magic": fields[0],
        "format_version": fields[1],
        "declared_size": fields[2],
        "header_bytes": fields[3],
        "checksum_word": fields[4],
        "fletcher_words": [fields[5], fields[6]],
        "model_count": fields[7],
        "descriptor_bytes": fields[8],
        "schema_version": fields[9],
        "declared_size_valid": fields[2] == len(data),
    }


def numeric_bundle(data: bytes) -> dict[str, object]:
    magic, version, model_count, table_offset_words = struct.unpack_from("<4I", data)
    table_offset = table_offset_words * 4
    if table_offset + model_count * 8 > len(data):
        raise ValueError('numeric index exceeds bundle')
    entries = []
    for index in range(model_count):
        count, offset = struct.unpack_from('<II', data, table_offset + index * 8)
        start, end = offset * 4, (offset + count) * 4
        if end > len(data):
            raise ValueError('numeric payload exceeds bundle')
        entries.append(dict(index=index, word_count=count, file_offset=start,
                            byte_length=count * 4, sha256=sha256(data[start:end])))
    return {
        "format": "line6-model-numeric-bundle",
        "magic": magic,
        "format_version": version,
        "model_count": model_count,
        "table_offset_words": table_offset_words,
        "entries": entries,
        "first_words": list(struct.unpack_from("<16I", data, 0x10)),
    }


def preset_bank(data: bytes) -> dict[str, object]:
    record_size = 0x1000
    if len(data) % record_size:
        raise ValueError("preset bank is not an integral number of 4-KiB records")
    records = []
    for index in range(len(data) // record_size):
        record = data[index * record_size : (index + 1) * record_size]
        name_bytes = record[0x81E : 0x81E + 64].split(b"\0", 1)[0]
        name = name_bytes.decode("ascii", errors="replace")
        records.append(
            {
                "index": index,
                "sha256": sha256(record),
                "nonzero": any(record),
                "name": name,
            }
        )
    return {
        "format": "line6-factory-preset-bank",
        "record_size": record_size,
        "record_count": len(records),
        "named_records": sum(bool(record["name"]) for record in records),
        "records": records,
    }


def analyze(root: Path) -> dict[str, object]:
    version_data: dict[str, list[bytes]] = {}
    for version in VERSIONS:
        directory = root / version / "l6ia"
        version_data[version] = [
            (directory / f"image-{image_id:02d}-decoded.bin").read_bytes()
            for image_id in range(10)
        ]

    images = []
    for image_id, data in enumerate(version_data["2.61.00"]):
        item: dict[str, object] = {
            "image_id": image_id,
            "size": len(data),
            "sha256": sha256(data),
            "entropy_bits_per_byte": round(entropy(data), 6),
            "nonzero_bytes": sum(byte != 0 for byte in data),
            "strings": string_inventory(data),
            "versions": {
                version: {
                    "size": len(version_data[version][image_id]),
                    "sha256": sha256(version_data[version][image_id]),
                }
                for version in VERSIONS
            },
        }
        if image_id <= 3:
            item["structure"] = arm_layout(image_id, data)
        elif image_id == 4:
            item["structure"] = sharc_boot_stream(data)
        elif image_id in (5, 7):
            item["structure"] = descriptor_bundle(data)
        elif image_id in (6, 8):
            item["structure"] = numeric_bundle(data)
        else:
            item["structure"] = preset_bank(data)
        images.append(item)

    # The sought resident service lies below image 2 and cannot occur in
    # model/preset payloads by load range. Literal scans are retained as an
    # additional independently reproducible negative check.
    resident = 0x1007E8E0
    literal_hits = {}
    for image_id, data in enumerate(version_data["2.61.00"]):
        hits = []
        for encoding in (resident.to_bytes(4, "little"), resident.to_bytes(4, "big")):
            start = 0
            while (offset := data.find(encoding, start)) >= 0:
                hits.append(offset)
                start = offset + 1
        literal_hits[str(image_id)] = sorted(set(hits))
    return {
        "format": "amplifi-tt-firmware-corpus-analysis-v1",
        "versions": list(VERSIONS),
        "image_count": 10,
        "image_ids": list(range(10)),
        "resident_target": resident,
        "resident_literal_hits": literal_hits,
        "images": images,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("versions_root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = analyze(args.versions_root)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"output={args.output}")
    print(f"sha256={sha256(args.output.read_bytes())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
