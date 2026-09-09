"""Instruction-pinned counterexample, not a scheduler/firmware emulator.

An interleaving remains unsafe unless an external owner excludes it. This
does not assert that stock producers actually interleave on the device.
"""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA
from decode_dsp_tx_ring import CAPACITY, STORAGE, decode


class ProducerExclusionTests(unittest.TestCase):
    def test_instruction_dependencies(self):
        image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), STOCK_SHA)
        elements = parse_primary_elements(image)
        for address, expected in (
            (0x1000a376, '0af01cff'),  # release before ring-copy call
            (0x1000a386, '0af082f9'),
            (0x1000a390, '0af007ff'),  # reacquire after ring-copy return
            (0x100145c0, 'd3f800a0'),  # cache old cursor in r10
            (0x100145e6, '5044'),      # memcpy destination uses cached cursor
            (0x100145ea, '6cf0faf9'),
            (0x100145f6, 'd8f80030fb18c8f80030'),  # reload cursor after copy
            (0x100146be, 'ab6905f11c001b19ab612146fff727ff'),
            (0x100824ee, 'fff7d4ff'),  # fixed-frame header call
            (0x1008279e, '082231460deb0203029403950092'),  # opcode 8, object/property, 8-byte prefix
            (0x10087930, '80688018076814328f42'),  # descriptor key +0 lookup, stride20
            (0x10087948, 'c4620110'),  # service table
            (0x10082ce6, 'c068fef762fe'),  # child +0xc descriptor identity read
            (0x10082cf0, '029ba34203d1c8f80070'),  # catalog symbol compare -> LPC child pointer
            (0x10081ed6, '04f5cc60294692f7f6fa'),  # object returned to context+0x660 pool
            (0x10081ef6, 'e669fff7f8ff2046fff7e1ff'),  # save sibling, recurse, free
            (0x10081f10, '6c61'),  # child head cleared only after traversal
            (0x10082c2a, 'fff7f9f9'),  # model sender after request registration
            (0x10082c38, 'fff7c8fb'),  # collect before model metadata commit
            (0x10082c3c, 'b0f1000812db'),  # failed completion skips reconstruction
            (0x10082c42, 'f36838463b613146fff775ff'),  # identity +0x10 then rebuild
            (0x10087996, 'b042074620d8'),  # descriptor count <= supplied capacity
            (0x100879b0, '029b013645f8143c'),  # catalog +8 -> runtime key
            (0x100879b8, '9df80c3005f8103c'),  # catalog +12 low byte -> runtime tag
            (0x100879c0, '049b45f80c3c'),  # catalog +16 -> runtime wire property ID
            (0x10087fda, '027914212a70'),  # runtime descriptor tag +4
            (0x10087fe6, '996860682a46fbf7b4f8'),  # wire ID +8, object pointer table+4, read
            (0x100824cc, 'f7b50446'),  # fixed frame saves 32 bytes
            (0x100824de, '089b'),  # fifth argument at original SP
            (0x100824fa, '2de9f0430546a3b0'),  # streamed local frame totals 168
            (0x1008250a, '2b9e2c9c'),  # sixth/seventh original stack arguments
            (0x10082516, '2a9b'),  # fifth original stack argument
            (0x1008257a, '2de9f743'),  # notification saves 40 bytes
            (0x10082588, 'ddf828800b9d'),  # fifth/sixth original arguments
            (0x10082524, 'fff7b9ff'),  # streamed-frame header call
            (0x100825a4, 'fff779ff'),  # notification header call
            (0x10082572, '104623b0bde8f083'),  # streamed common return
            (0x100825b2, '03b0bde8f043fff766bf'),  # notification tail exit
            (0x10082470, '10b5036814461b689847'),  # source virtual read slot zero
            (0x1008247a, '002803dba04218bf6ff0280010bd'),  # short read -> -41
            (0x10081d90, '50f8103b2b6093f70cfa'),  # return shared stream then unlock
            (0x1008020c, '647a0010'),  # payload source object
            (0x1000c71c, '48c70010'),  # source constructor vtable literal
            (0x1000c748, '7fc60010'),  # source read slot
            (0x1000c6a8, '74f09bf9'),  # cached data memcpy
            (0x1000c6be, 'fff766ff002804db761b7f19'),  # reload before count decrement
            (0x1000c9f8, 'e0860010'),  # storage wait notification
            (0x1000c834, 'e0860010'),  # completion uses same notification
            (0x1008446a, '92f786b892f7aeb8'),  # wait and signal thunks
            (0x10008f58, '0dc80010'),  # completion entry pointer
            (0x10087748, '185b0010'),  # alternate stream, not DSP instance
            (0x100878f0, '5c640010'),  # second alternate stream
            (0x10082a84, '204639463246bde8f041fff78fbf'),  # binding tail call
            (0x1000a780, '09f0a8ff'),  # incoming writable span
            (0x1000a7a0, '76f01ff9'),  # incoming payload copy
            (0x1000a7a8, '09f0d0ff'),  # incoming span commit
            (0x1000a188, '4ff0ff33c0f8d831c0f8cc317047'),  # timer-only close tail
            (0x1000a294, '0af050f9'),  # reopen RX reset
            (0x1000a298, '04f15000bde810400af04ab9'),  # reopen TX reset
            (0x10009ef2, '808ac9b200f47f4008437047'),  # compose, not allocate
            (0x1000a692, 'bdf82810b4f8a821914240f0ae80'),  # selector match
            (0x1000a6b0, '94f8c531c3eb09035bb2012b40f0a780'),  # sequence step
            (0x10009b38, '25ea0e08e04505d18e4503d2'),  # route match + numeric-mask order
            (0x10009b44, '5168012639605188'),  # selected route output and mask
            (0x10084524, '70b584680646'),  # work owner at +8
            (0x10084534, '43b9'),  # already-linked item skips append/signal
            (0x100165d8, '00f026f9'),  # notification reads regular task-list head
            (0x100165e2, 'a268aa420bd1'),  # compare task wait object at +8
            (0x10016600, 'a46a14b1002becd0'),  # next +0x28, stop at null/match
            (0x10016828, '014b18687047'),
            (0x10016830, '60000010'),  # head, not current-task accessor
            (0x10009274, '034b4ff080521a60bff36f8f7047'),  # pend, ISB, return
            (0x10009284, '04ed00e0'),  # ICSR address
        ):
            expected = bytes.fromhex(expected)
            element = next(e for e in elements if e.destination <= address
                           and address + len(expected) <= e.runtime_end)
            offset = element.file_offset_for_runtime(address)
            self.assertEqual(image[offset:offset + len(expected)], expected)

    def test_hidden_copy_can_corrupt_data_with_plausible_final_metadata(self):
        ring = bytearray(b'?' * CAPACITY)
        words = [STORAGE, CAPACITY, 0, 0, 0, 0, 0, 0]
        stock_payload = b'S' * 8
        custom_frame = b'C' * 16

        # Stock has released its mutex and cached the destination, but has
        # not yet copied or changed any metadata. A new producer cannot see
        # that local cursor in a RAM snapshot, even a perfectly coherent one.
        stock_destination = words[3]
        before = struct.pack('<8I', *words)
        for _ in range(3):
            observed = decode(struct.pack('<8I', *words))
            self.assertTrue(observed['structurally_plausible'])
            self.assertEqual(observed['plausible_free_bytes'], CAPACITY)
            self.assertEqual(observed['unpublished_bytes_raw'], 0)
            self.assertFalse(observed['submission_authorized'])
            self.assertEqual(struct.pack('<8I', *words), before)

        # Hypothetical custom admission while stock is paused. Even making
        # this entire operation atomic does not invalidate stock's local r10.
        ring[0:16] = custom_frame
        words[3] = words[6] = words[7] = 16

        # Resume the pinned stock ordering: copy using old r10, then reload
        # the shared cursor and advance it, then account and publish.
        ring[stock_destination:stock_destination + 8] = stock_payload
        words[3] = (words[3] + 8) % CAPACITY
        words[6] += 8
        words[7] += 8
        observed = decode(struct.pack('<8I', *words))
        self.assertTrue(observed['structurally_plausible'])
        self.assertEqual(observed['queued_bytes_raw'], 24)
        self.assertEqual(observed['unpublished_bytes_raw'], 0)
        self.assertFalse(observed['submission_authorized'])
        self.assertEqual(ring[:24], b'S' * 8 + b'C' * 8 + b'?' * 8)
        self.assertNotEqual(ring[:24], custom_frame + stock_payload)
        self.assertNotEqual(ring[:24], stock_payload + custom_frame)


if __name__ == '__main__':
    unittest.main()
