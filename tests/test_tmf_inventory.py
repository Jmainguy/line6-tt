import hashlib
import struct
import unittest
import zlib

from tools.tmf_inventory import parse_chunks, replace_uncompressed_data


def fixture(decoded=b"L6IA" + bytes(60)):
    head = bytearray(52)
    struct.pack_into(">I", head, 16, len(decoded))
    head[20:36] = hashlib.md5(decoded).digest()
    dinf = bytearray(16)
    struct.pack_into(">I", dinf, 12, len(decoded))
    compressed = zlib.compress(decoded, 9)
    body = b"L6FF" + b"HEAD" + struct.pack(">I", len(head)) + head
    body += b"dinf" + struct.pack(">I", len(dinf)) + dinf
    body += b"data" + struct.pack(">I", len(compressed)) + compressed
    if len(compressed) & 1:
        body += b"\0"
    return b"FORM" + struct.pack(">I", len(body)) + body


class TmfTests(unittest.TestCase):
    def test_noop_is_byte_identical(self):
        raw = fixture()
        self.assertEqual(replace_uncompressed_data(raw, b"L6IA" + bytes(60)), raw)

    def test_replacement_updates_integrity_and_lengths(self):
        raw = replace_uncompressed_data(fixture(), b"L6IA" + bytes(range(60)))
        chunks = {tag: (start, size) for tag, _, start, size in parse_chunks(raw)}
        start, size = chunks[b"data"]
        decoded = zlib.decompress(raw[start:start + size])
        self.assertEqual(decoded, b"L6IA" + bytes(range(60)))
        head_start, _ = chunks[b"HEAD"]
        self.assertEqual(raw[head_start + 20:head_start + 36], hashlib.md5(decoded).digest())


if __name__ == "__main__":
    unittest.main()
