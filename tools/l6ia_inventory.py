#!/usr/bin/env python3
"""Inventory and extract Line 6 L6IA image archives without modifying them."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import struct
import zlib


MAGIC = b"L6IA"
ARCHIVE_PREFIX_SIZE = 0x18
IMAGE_METADATA_SIZE = 0x224
IMAGE_INNER_MAGIC = 0x56112603


def reverse_words(data: bytes) -> bytes:
    """Reverse bytes within every 32-bit word, preserving word order."""
    if len(data) % 4:
        raise ValueError("word-oriented image length is not divisible by four")
    return b"".join(data[offset : offset + 4][::-1] for offset in range(0, len(data), 4))


@dataclass(frozen=True)
class Image:
    image_id: int
    firmware_version: int
    image_type: int
    target: int
    stored_elements: int
    build_words: tuple[int, int, int]
    compatibility_version: int
    stored_crc32: int
    payload_length: int
    record_offset: int
    payload_offset: int
    payload_sha256: str
    decoded_sha256: str


@dataclass(frozen=True)
class Archive:
    format_version: int
    root_count: int
    node_count: int
    image_count: int
    images: tuple[Image, ...]

    @classmethod
    def parse(cls, data: bytes) -> "Archive":
        if len(data) < ARCHIVE_PREFIX_SIZE or data[:4] != MAGIC:
            raise ValueError("not an L6IA archive")
        format_version, root_count, node_count, prefix_size, image_count = struct.unpack_from(
            ">IIIII", data, 4
        )
        if prefix_size != 0x40:
            raise ValueError(f"unsupported serialized root size: 0x{prefix_size:x}")
        offset = ARCHIVE_PREFIX_SIZE
        images: list[Image] = []
        for expected_id in range(image_count):
            if offset + IMAGE_METADATA_SIZE > len(data):
                raise ValueError(f"image {expected_id} metadata extends beyond archive")
            fields = struct.unpack_from(">13I", data, offset)
            (
                image_id,
                firmware_version,
                image_type,
                target,
                stored_elements,
                build0,
                build1,
                build2,
                reserved,
                inner_magic,
                compatibility_version,
                stored_crc32,
                payload_length,
            ) = fields
            if image_id != expected_id:
                raise ValueError(f"expected image ID {expected_id}, got {image_id}")
            if target != 4:
                raise ValueError(f"image {image_id} has unsupported target {target}")
            if reserved != 0 or inner_magic != IMAGE_INNER_MAGIC:
                raise ValueError(f"image {image_id} has invalid metadata marker")
            if stored_elements * 4 != 0x200 + payload_length:
                raise ValueError(f"image {image_id} element count does not match payload length")
            payload_offset = offset + IMAGE_METADATA_SIZE
            end = payload_offset + payload_length
            if end > len(data):
                raise ValueError(f"image {image_id} payload extends beyond archive")
            payload = data[payload_offset:end]
            decoded = reverse_words(payload)
            calculated_crc = zlib.crc32(decoded) & 0xFFFFFFFF
            if calculated_crc != stored_crc32:
                raise ValueError(
                    f"image {image_id} CRC mismatch: stored=0x{stored_crc32:08x}, "
                    f"calculated=0x{calculated_crc:08x}"
                )
            images.append(
                Image(
                    image_id,
                    firmware_version,
                    image_type,
                    target,
                    stored_elements,
                    (build0, build1, build2),
                    compatibility_version,
                    stored_crc32,
                    payload_length,
                    offset,
                    payload_offset,
                    hashlib.sha256(payload).hexdigest(),
                    hashlib.sha256(decoded).hexdigest(),
                )
            )
            offset = end
        if offset != len(data):
            raise ValueError(f"archive has {len(data) - offset} trailing bytes")
        return cls(format_version, root_count, node_count, image_count, tuple(images))


def replace_decoded_image(data: bytes, image_id: int, decoded: bytes) -> bytes:
    """Replace one same-size decoded payload and refresh its archive CRC.

    All unknown metadata bytes remain byte-for-byte intact. Restricting this to
    same-size replacements keeps record offsets and serialized tree metadata
    unchanged, which is the safe shape for a minimal code patch.
    """
    archive = Archive.parse(data)
    if not 0 <= image_id < archive.image_count:
        raise ValueError(f"image ID {image_id} is outside this archive")
    image = archive.images[image_id]
    if len(decoded) != image.payload_length:
        raise ValueError("replacement image must have the original decoded length")
    result = bytearray(data)
    wire = reverse_words(decoded)
    result[image.payload_offset : image.payload_offset + image.payload_length] = wire
    struct.pack_into(">I", result, image.record_offset + 11 * 4, zlib.crc32(decoded) & 0xFFFFFFFF)
    Archive.parse(bytes(result))
    return bytes(result)


def replace_decoded_image_resized(data: bytes, image_id: int, decoded: bytes) -> bytes:
    """Replace one decoded payload, allowing its word-aligned size to change.

    The L6IA format serializes records consecutively, so changing one payload's
    length moves later record offsets but does not require modifying their
    metadata.  This function updates only the selected record's element count,
    CRC, payload length, and payload bytes, then reparses the complete archive.
    """
    archive = Archive.parse(data)
    if not 0 <= image_id < archive.image_count:
        raise ValueError(f"image ID {image_id} is outside this archive")
    if len(decoded) % 4:
        raise ValueError("replacement image length must be divisible by four")
    image = archive.images[image_id]
    wire = reverse_words(decoded)
    metadata = bytearray(data[image.record_offset : image.payload_offset])
    struct.pack_into(">I", metadata, 4 * 4, (0x200 + len(decoded)) // 4)
    struct.pack_into(">I", metadata, 11 * 4, zlib.crc32(decoded) & 0xFFFFFFFF)
    struct.pack_into(">I", metadata, 12 * 4, len(decoded))
    old_end = image.payload_offset + image.payload_length
    result = data[: image.record_offset] + bytes(metadata) + wire + data[old_end:]
    Archive.parse(result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path, nargs="?", help="optional extraction directory")
    args = parser.parse_args()
    data = args.archive.read_bytes()
    archive = Archive.parse(data)
    manifest = {
        "input": str(args.archive),
        "input_size": len(data),
        "input_sha256": hashlib.sha256(data).hexdigest(),
        **asdict(archive),
    }
    print(json.dumps(manifest, indent=2))
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        for image in archive.images:
            payload = data[image.payload_offset : image.payload_offset + image.payload_length]
            (args.output / f"image-{image.image_id:02d}-wire.bin").write_bytes(payload)
            (args.output / f"image-{image.image_id:02d}-decoded.bin").write_bytes(
                reverse_words(payload)
            )
        (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
