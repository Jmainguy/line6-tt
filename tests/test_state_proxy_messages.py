import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from proxy_message import decode_scalar_state_write, decode_object_mode, decode_scalar_property_write, decode_state_read, decode_property_read


class StateProxyTests(unittest.TestCase):
    def test_state_read_shape_and_family(self):
        frame = struct.pack('<4I', 0x0a000002, 42, 123, 20)
        result = decode_state_read(frame)
        self.assertEqual((result.request_word, result.object_handle, result.state_id), (42, 123, 20))
        with self.assertRaises(ValueError):
            decode_property_read(frame)
        with self.assertRaises(ValueError):
            decode_state_read(struct.pack('<4I', 0x08000002, 42, 123, 20))
        for request in (0, 0xffffffff):
            with self.assertRaises(ValueError):
                decode_state_read(struct.pack('<4I', 0x0a000002, request, 123, 20))
        for length in range(16):
            with self.assertRaises(ValueError):
                decode_state_read(frame[:length])
        with self.assertRaises(ValueError):
            decode_state_read(frame + bytes(4))

    def frame(self, opcode, value=1):
        return struct.pack('<5I', (opcode << 24) | 3, 0xffffffff, 123, 20, value)

    def test_raw_scalar_preserved(self):
        for value in (0, 1, 0x3f800000, 0x7fc00000, 0xffffffff):
            result = decode_scalar_state_write(self.frame(9, value))
            self.assertEqual((result.object_handle, result.state_id, result.value_bits), (123, 20, value))
            mode = decode_object_mode(self.frame(7, value))
            self.assertEqual((mode.object_handle, mode.selector, mode.value), (123, 20, value))

    def test_operation_families_never_interchange(self):
        decoders = {5: decode_scalar_property_write, 7: decode_object_mode, 9: decode_scalar_state_write}
        for opcode, decoder in decoders.items():
            decoder(self.frame(opcode))
            for wrong in set(decoders) - {opcode}:
                with self.assertRaises(ValueError):
                    decoder(self.frame(wrong))

    def test_lengths_and_identifiers(self):
        for opcode, decoder in ((7, decode_object_mode), (9, decode_scalar_state_write)):
            frame = self.frame(opcode)
            for length in range(20):
                with self.assertRaises(ValueError):
                    decoder(frame[:length])
            for extra in (b'\0', bytes(4)):
                with self.assertRaises(ValueError):
                    decoder(frame + extra)
            for identifier in (0, 1, 0xfffffffe):
                with self.assertRaises(ValueError):
                    decoder(frame[:4] + struct.pack('<I', identifier) + frame[8:])
            with self.assertRaises(ValueError):
                decoder(struct.pack('<I', opcode << 24 | 2) + frame[4:])
