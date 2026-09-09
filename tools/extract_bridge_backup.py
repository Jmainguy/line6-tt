#!/usr/bin/env python3
"""Offline-only extraction of a hash-confirmed, CRC-validated MainCode backup."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from amplifi_loader_elements import parse_primary_elements
from slot_bridge_v3 import validate_main_slot_envelope


def extract(source: Path, output: Path, expected_sha256: str) -> dict:
    if len(expected_sha256) != 64 or any(c not in '0123456789abcdef' for c in expected_sha256):
        raise ValueError('confirmation must be 64 lowercase hexadecimal characters')
    envelope = source.read_bytes()
    if hashlib.sha256(envelope).hexdigest() != expected_sha256:
        raise ValueError('backup envelope SHA-256 does not match confirmation')
    payload = validate_main_slot_envelope(envelope)
    parse_primary_elements(payload)
    # Exclusive creation preserves both existing candidates and the source.
    with output.open('xb') as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    if output.read_bytes() != payload:
        raise ValueError('extracted payload disk readback mismatch')
    return dict(source=str(source), output=str(output),
                envelope_sha256=expected_sha256,
                payload_sha256=hashlib.sha256(payload).hexdigest(),
                payload_bytes=len(payload), header_removed_bytes=512,
                inner_and_outer_crc_valid=True, device_access=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--confirm-envelope-sha256', required=True)
    args = parser.parse_args()
    print(json.dumps(extract(args.source, args.output, args.confirm_envelope_sha256), indent=2))
