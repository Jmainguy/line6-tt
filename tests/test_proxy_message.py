import struct
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from proxy_message import (decode, decode_reply, decode_property_read,
                           decode_scalar_property_reply, decode_cached_scalar)


class ProxyMessageTests(unittest.TestCase):
    def test_cached_scalar_layout(self):
        for tag in (1, 2, 3, 5, 7):
            record = struct.pack("<IIB3sI", 0x10002000, 245, tag, b"abc", 0xdeadbeef)
            self.assertEqual(decode_cached_scalar(record, 0x10002000, 245), (tag, 0xdeadbeef))

    def test_cached_scalar_identity_and_type_rejections(self):
        record = struct.pack("<4I", 0x10002000, 245, 1, 7)
        for obj, prop in ((0, 245), (0x10002001, 245), (0x10002004, 245),
                          (0x10002000, 246), (0x10002000, -1)):
            with self.assertRaises(ValueError):
                decode_cached_scalar(record, obj, prop)
        for bad in (record[:-1], record + b"x", struct.pack("<4I", 0x10002000, 245, 4, 7),
                    struct.pack("<4I", 0x10002000, 245, 6, 7)):
            with self.assertRaises(ValueError):
                decode_cached_scalar(bad, 0x10002000, 245)

    def test_scalar_reply_tag_mask_and_raw_bits(self):
        tags = [tag for tag in range(8) if ((0x75000000 << tag) & 0x80000000)]
        self.assertEqual(tags, [1, 2, 3, 5, 7])
        for tag in tags:
            self.assertEqual(decode_scalar_property_reply(struct.pack("<III", 9, 1, 0xffffffff),
                                                         9, tag), 0xffffffff)

    def test_scalar_reply_rejects_unsafe_shapes(self):
        good = struct.pack("<III", 9, 1, 123)
        for expected in (0, -1, 0xffffffff, 0x100000000, 8):
            with self.assertRaises(ValueError):
                decode_scalar_property_reply(good, expected, 1)
        for tag in (0, 4, 6, 8, -1):
            with self.assertRaises(ValueError):
                decode_scalar_property_reply(good, 9, tag)
        for wire in (struct.pack("<II", 9, 0), struct.pack("<IIII", 9, 2, 123, 456),
                     struct.pack("<Ii", 9, -7), struct.pack("<IIII", 0, 2, 123, 456)):
            with self.assertRaises(ValueError):
                decode_scalar_property_reply(wire, 9, 1)

    def test_property_read_request_identifier_domain(self):
        for request in (1, 7, 0xfffffffe):
            d = decode_property_read(struct.pack("<4I", 0x08000002, request, 123, 21))
            self.assertEqual((d.request_word, d.object_handle, d.property_id), (request, 123, 21))
        for request in (0, 0xffffffff):
            with self.assertRaises(ValueError):
                decode_property_read(struct.pack("<4I", 0x08000002, request, 123, 21))

    def test_property_read_rejects_other_operation_and_shapes(self):
        for wire in (struct.pack("<4I", 0x05000002, 7, 123, 21),
                     struct.pack("<3I", 0x08000001, 7, 123),
                     struct.pack("<5I", 0x08000003, 7, 123, 21, 0),
                     struct.pack("<3I", 0x08000002, 7, 123)):
            with self.assertRaises(ValueError):
                decode_property_read(wire)

    def test_reply_header_is_not_request_header(self):
        wire = struct.pack("<3I", 7, 1, 0x1234)
        reply = decode_reply(wire)
        self.assertEqual(reply.request_word, 7)
        self.assertIsNone(reply.error)
        self.assertEqual(reply.payload, struct.pack("<I", 0x1234))
        with self.assertRaises(ValueError):
            decode(wire)

    def test_error_reply(self):
        for error in (-1, -41, -2147483648):
            wire = struct.pack("<Ii", 7, error)
            self.assertEqual(decode_reply(wire).error, error)
            with self.assertRaises(ValueError):
                decode_reply(wire + bytes(4))

    def test_notification(self):
        wire = struct.pack("<5I", 0, 3, 123, 21, 0)
        self.assertEqual(decode_reply(wire).payload, wire[8:])
        for count in (0, 1):
            with self.assertRaises(ValueError):
                decode_reply(struct.pack("<II", 0, count) + bytes(count * 4))

    def test_reply_capacity_and_overflow(self):
        self.assertEqual(len(decode_reply(struct.pack("<II", 7, 128) + bytes(512)).payload), 512)
        for count in (129, 0x40000000, 0x7fffffff):
            with self.assertRaises(ValueError):
                decode_reply(struct.pack("<II", 7, count))

    def test_reply_exact_length(self):
        self.assertEqual(decode_reply(struct.pack("<II", 7, 0)).payload, b"")
        for wire in (bytes(7), struct.pack("<II", 7, 1),
                     struct.pack("<II", 7, 0) + bytes(4)):
            with self.assertRaises(ValueError):
                decode_reply(wire)

    def test_scalar_write_shape(self):
        # Synthetic specimen from recovered builder; not a captured packet.
        wire = struct.pack("<5I", 0x05000003, 0xffffffff, 123, 21, 0)
        msg = decode(wire)
        self.assertEqual((msg.operation, msg.request_word), (5, 0xffffffff))
        self.assertEqual(struct.unpack("<3I", msg.payload), (123, 21, 0))

    def test_read_shape(self):
        wire = struct.pack("<4I", 0x08000002, 7, 123, 21)
        self.assertEqual(decode(wire).operation, 8)
        self.assertEqual(len(decode(wire).payload), 8)

    def test_rejects_length_mismatch(self):
        for wire in (bytes(7), struct.pack("<II", 1, 0),
                     struct.pack("<II", 0, 0) + bytes(4),
                     struct.pack("<II", 0xffffff, 0)):
            with self.assertRaises(ValueError):
                decode(wire)
