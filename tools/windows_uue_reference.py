#!/usr/bin/env python3
"""Build the stock UUE wire manifest directly from Windows serializer semantics.

This is deliberately independent of the Rust implementation.  It follows the
field order and native-element conversions recovered at updater addresses
0x004c73d0 (handshake), 0x004c7340/0x004c7130 (chunk), and 0x004c87c0
(chunk loop).  It is offline-only and prints a JSON manifest; it never opens a
USB device.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib

from l6ia_inventory import Archive, reverse_words
from tmf_inventory import parse_chunks


ELEMENT_BYTES = 4


def command(command_id: int) -> bytes:
    return bytes((0xAA, 0, 0, command_id))


def le32(value: int) -> bytes:
    return struct.pack("<I", value)


def fletcher_words(payload: bytes) -> tuple[int, int]:
    if len(payload) % 4:
        raise ValueError("payload is not word aligned")
    total = cumulative = 0
    for (word,) in struct.iter_unpack("<I", payload):
        total = (total + word) & 0xFFFFFFFF
        cumulative = (cumulative + total) & 0xFFFFFFFF
    return total, cumulative


def update_chunk(sequence: int, payload: bytes) -> bytes:
    total, cumulative = fletcher_words(payload)
    return b"".join(
        (
            command(7),
            le32(sequence),
            le32(total),
            le32(cumulative),
            le32(len(payload) // 4),
            payload,
        )
    )


def handshake_segments(fields: tuple[int, ...]) -> list[bytes]:
    return [command(5), *(le32(value) for value in fields), le32(1), le32(0), le32(0)]


def update_chunk_segments(sequence: int, payload: bytes) -> list[bytes]:
    total, cumulative = fletcher_words(payload)
    return [
        command(7),
        le32(sequence),
        le32(total),
        le32(cumulative),
        le32(len(payload) // 4),
        *(payload[offset : offset + 64] for offset in range(0, len(payload), 64)),
    ]


def boundary_sha256(segments: list[bytes]) -> str:
    framed = b"".join(le32(len(segment)) + segment for segment in segments)
    return hashlib.sha256(framed).hexdigest()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--max-elements", type=int, default=1024)
    parser.add_argument("--stream-buffer-bytes", type=int, default=0x200)
    args = parser.parse_args()
    if args.max_elements < 1:
        raise SystemExit("--max-elements must be positive")
    if args.stream_buffer_bytes < ELEMENT_BYTES or args.stream_buffer_bytes % ELEMENT_BYTES:
        raise SystemExit("--stream-buffer-bytes must be a positive multiple of four")

    raw = args.firmware.read_bytes()
    chunks = {tag: (start, size) for tag, _, start, size in parse_chunks(raw)}
    data_start, data_size = chunks[b"data"]
    decoded = zlib.decompress(raw[data_start : data_start + data_size])
    archive = Archive.parse(decoded)
    chunk_size = min(args.max_elements * ELEMENT_BYTES, args.stream_buffer_bytes)
    image_manifests = []
    complete_script_wire = bytearray()
    complete_script_segments: list[bytes] = []
    for image in archive.images[:6]:
        # DoUpdate's MemoryInStream begins at record +0x24. The declared count
        # covers the final 0x200 metadata bytes and the image payload.
        stream_start = image.record_offset + 0x24
        stream_end = stream_start + image.stored_elements * ELEMENT_BYTES
        stream = reverse_words(decoded[stream_start:stream_end])
        handshake_fields = (
            image.image_id,
            image.build_words[2],
            image.stored_elements,
            image.build_words[0],
            image.build_words[1],
        )
        handshake_parts = handshake_segments(handshake_fields)
        handshake = b"".join(handshake_parts)
        chunk_parts = [
            update_chunk_segments(sequence, stream[offset : offset + chunk_size])
            for sequence, offset in enumerate(range(0, len(stream), chunk_size))
        ]
        wire_chunks = [b"".join(parts) for parts in chunk_parts]
        chunk_wire = b"".join(wire_chunks)
        successful_image_wire = handshake + command(6) + chunk_wire + command(9)
        successful_image_segments = [
            *handshake_parts,
            command(6),
            *(segment for parts in chunk_parts for segment in parts),
            command(9),
        ]
        complete_script_wire.extend(successful_image_wire)
        complete_script_segments.extend(successful_image_segments)
        first_sum = fletcher_words(stream[:chunk_size])
        last_payload = stream[(len(wire_chunks) - 1) * chunk_size :]
        last_sum = fletcher_words(last_payload)
        image_manifests.append(
            {
                "image_id": image.image_id,
                "handshake_fields": list(handshake_fields),
                "handshake_hex": handshake.hex(),
                "handshake_sha256": sha256(handshake),
                "handshake_segment_lengths": [len(segment) for segment in handshake_parts],
                "handshake_boundary_sha256": boundary_sha256(handshake_parts),
                "stream_elements": len(stream) // ELEMENT_BYTES,
                "stream_bytes": len(stream),
                "stream_sha256": sha256(stream),
                "chunk_count": len(wire_chunks),
                "chunk_wire_bytes": len(chunk_wire),
                "chunk_wire_sha256": sha256(chunk_wire),
                "chunk_boundary_sha256": boundary_sha256(
                    [segment for parts in chunk_parts for segment in parts]
                ),
                "first_chunk": {
                    "elements": min(args.max_elements, len(stream) // ELEMENT_BYTES),
                    "fletcher": list(first_sum),
                    "sha256": sha256(wire_chunks[0]),
                    "header_hex": wire_chunks[0][:20].hex(),
                },
                "last_chunk": {
                    "sequence": len(wire_chunks) - 1,
                    "elements": len(last_payload) // ELEMENT_BYTES,
                    "fletcher": list(last_sum),
                    "sha256": sha256(wire_chunks[-1]),
                    "header_hex": wire_chunks[-1][:20].hex(),
                },
                "successful_image_wire_bytes": len(successful_image_wire),
                "successful_image_wire_sha256": sha256(successful_image_wire),
                "successful_image_boundary_sha256": boundary_sha256(successful_image_segments),
            }
        )

    first = image_manifests[0]
    manifest = {
        "source_tmf_sha256": sha256(raw),
        "l6ia_sha256": sha256(decoded),
        "max_elements": args.max_elements,
        "stream_buffer_bytes": args.stream_buffer_bytes,
        "effective_elements": chunk_size // ELEMENT_BYTES,
        "selected_image_ids": [image["image_id"] for image in image_manifests],
        "images": image_manifests,
        "complete_script_wire_bytes": len(complete_script_wire),
        "complete_script_wire_sha256": sha256(complete_script_wire),
        "complete_script_boundary_sha256": boundary_sha256(complete_script_segments),
        # Preserve image-0 aliases used by the earlier independent regression.
        **first,
    }
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
