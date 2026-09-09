import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from analyze_firmware_corpus import parse_sharc_blocks, sharc_boot_stream
from sharc_transport_markers import analyze, unpack_l48, decode_selected


class SharcTransportTests(unittest.TestCase):
    def test_receive_field_extracts(self):
        artifact = analyze((ROOT / 'evidence/derived/l6ia/image-04-decoded.bin').read_bytes())
        window = {i['address']: i for i in artifact['receive_state_window']}
        for address, rn, rx, bit, length, signed in (
                (0x8d040, 6, 9, 16, 8, False),
                (0x8d042, 11, 2, 0, 8, True),
                (0x8d060, 2, 2, 0, 8, True)):
            d = window[address]
            self.assertEqual((d['operation'], d['rn'], d['rx'], d['bit'],
                              d['length'], d['sign_extend']),
                             ('FEXT', rn, rx, bit, length, signed))
        # Encoding fields, not an emulator: retain even off-scale inputs.
        for bit in range(64):
            for length in range(64):
                field = bit | length << 6
                word = (0x023e00100000 | ((field >> 8) << 27)
                        | ((field & 255) << 8))
                d = decode_selected(word, 0)
                self.assertEqual((d['bit'], d['length']), (bit, length))

    def test_type19_modify_and_type6_parallel_memory_decode(self):
        modify = decode_selected(0x161900000005, 0x8d02e)
        self.assertEqual(modify, {
            "address": 0x8d02e, "word": "161900000005",
            "kind": "type19a_index_modify", "operation": "MODIFY",
            "source_index": 1, "destination_index": 2,
            "immediate": 5, "signed_immediate": 5,
        })
        combined = decode_selected(0x857e1690104c, 0x8d030)
        self.assertEqual((combined["kind"], combined["memory"], combined["index"],
                          combined["modify"], combined["direction"], combined["dreg"]),
                         ("type6a_shift_memory", "DM", 2, 5, "read", 13))
        self.assertEqual((combined["operation"], combined["rn"], combined["rx"],
                          combined["bit"], combined["length"], combined["sign_extend"]),
                         ("FEXT", 4, 12, 16, 8, False))
        indexed = decode_selected(0x043f6902a020, 0x8d07b)
        self.assertEqual((indexed["kind"], indexed["source_index"],
                          indexed["destination_index"], indexed["modify"]),
                         ("type7a_compute_index_modify", 5, 4, 5))
        transfer = decode_selected(0x70ff88800000, 0x8d007)
        self.assertEqual((transfer["source_ureg_name"],
                          transfer["destination_ureg_name"]), ("R15", "I1"))

    def test_branch_modifiers_and_indirect_epilogue(self):
        for b in range(2):
            for a in range(2):
                for j in range(2):
                    for ci in range(2):
                        word = (0x073e00000010 | (b << 39) | (a << 38)
                                | (j << 26) | (ci << 24))
                        d = decode_selected(word, 0x100)
                        self.assertEqual((d["branch"], d["abort_loop"], d["delayed"],
                                          d["clear_interrupt"], d["target"]),
                                         ("call" if b else "jump", bool(a), bool(j), bool(ci), 0x110))
        d = decode_selected(0x083f34000000, 0)
        self.assertEqual((d["kind"], d["branch"], d["index"], d["modify"],
                          d["condition"], d["delayed"], d["compute"]),
                         ("type9a_indirect", "jump", 12, 14, "TRUE", True, 0))
        self.assertNotIn("target", d)
        artifact = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
        window = {i["address"]: i for i in artifact["receive_state_window"]}
        self.assertFalse(window[0x8d03b]["delayed"])
        for a, offset in ((0x8d0d9, 17), (0x8d0dc, 18)):
            self.assertTrue(window[a]["delayed"])
            self.assertEqual((window[a+1]["direction"], window[a+1]["ureg_code"],
                              window[a+1]["index"], window[a+1]["signed_modifier"]),
                             ("write", 46, 2, offset))
            self.assertEqual(window[a+2]["word"], "000000000000")

    def test_receive_callee_saved_state(self):
        d = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
        spans = {w["start"]: w for w in d["receive_callee_windows"]}
        self.assertEqual({a: w["end_exclusive"] for a, w in spans.items()},
                         {0x8e189: 0x8e1a9, 0x8e1a9: 0x8e1ba,
                          0x8c813: 0x8c845, 0x8d4d7: 0x8d4f5,
                          0x8cabf: 0x8caf1, 0x8c8d0: 0x8c8d7,
                          0x8c192: 0x8c1b1})
        for start, w in spans.items():
            self.assertEqual([x["address"] for x in w["instructions"]],
                             list(range(start, w["end_exclusive"])))
        nested = {x["address"]: x for x in spans[0x8d4d7]["instructions"]}
        for address, direction in ((0x8d4d9, "write"), (0x8d4ef, "read")):
            x = nested[address]
            self.assertEqual((x["kind"], x["ureg_code"], x["memory"], x["index"],
                              x["signed_modifier"], x["direction"]),
                             ("type15a", 14, "DM", 6, -3, direction))
        self.assertEqual((nested[0x8d4e1]["source_ureg"],
                          nested[0x8d4e1]["destination_ureg"]), (0, 14))
        self.assertEqual((nested[0x8d4e9]["source_ureg"],
                          nested[0x8d4e9]["destination_ureg"]), (14, 4))
        calls = {a: x["target"] for a, x in nested.items() if x.get("kind") == "type25a_cjump"}
        self.assertEqual(calls, {0x8d4dc: 0x8c39c, 0x8d4e2: 0x8e1a9,
                                 0x8d4e6: 0x8cabf, 0x8d4ea: 0x8c3a4})
        deeper = {x["address"]: x for x in spans[0x8cabf]["instructions"]}
        for a, direction in ((0x8cac6, "write"), (0x8cad7, "read"), (0x8caec, "read")):
            self.assertEqual((deeper[a]["ureg_code"], deeper[a]["signed_modifier"],
                              deeper[a]["direction"]), (14, -4, direction))
        self.assertEqual(deeper[0x8cacd]["parallel_alu"],
                         {"operation": "PASS", "rn": 14, "rx": 0})
        self.assertEqual(deeper[0x8cae4]["target"], 0x8c8d0)
        wrapper = {x["address"]: x for x in spans[0x8c8d0]["instructions"]}
        self.assertEqual(wrapper[0x8c8d0]["target"], 0x8c192)
        self.assertEqual((wrapper[0x8c8d4]["kind"], wrapper[0x8c8d4]["branch"],
                          wrapper[0x8c8d4]["index"], wrapper[0x8c8d4]["modify"]),
                         ("type9a_indirect", "jump", 12, 14))
        consumer = {x["address"]: x for x in spans[0x8c192]["instructions"]}
        calls = {a: x["target"] for a, x in consumer.items()
                 if x.get("kind") in ("type8a", "type25a_cjump") and
                 x.get("branch", "call") == "call"}
        self.assertEqual(calls, {0x8c194: 0x8c34d, 0x8c19d: 0x8c205,
                                 0x8c1a5: 0x8c351, 0x8c1aa: 0x8c26d})
        self.assertEqual((consumer[0x8c195]["direction"],
                          consumer[0x8c195]["index"],
                          consumer[0x8c195]["signed_modifier"]),
                         ("read", 4, 0))
        self.assertEqual(consumer[0x8c196]["operation"], "INC")
        self.assertEqual((consumer[0x8c199]["direction"],
                          consumer[0x8c199]["index"],
                          consumer[0x8c199]["signed_modifier"]),
                         ("write", 4, 0))

    def test_immediate_modifier_memory_fields(self):
        for group in range(2):
            for index in range(8):
                for direction in range(2):
                    for long_word in range(2):
                        for reg in range(128):
                            w = ((5 << 45) | (group << 44) | (index << 41)
                                 | (direction << 40) | (long_word << 39)
                                 | (reg << 32) | 0xfffffff3)
                            d = decode_selected(w, 0)
                            self.assertEqual((d["memory"], d["index"], d["direction"],
                                              d["long_word"], d["ureg_code"],
                                              d["signed_modifier"], d["index_updated"]),
                                             ("PM" if group else "DM", index + 8 * group,
                                              "write" if direction else "read", bool(long_word),
                                              reg, -13, False))
        d = decode_selected(0xac04fffffff3, 0x8d1e3)
        self.assertEqual((d["index"], d["ureg_code"], d["direction"]), (6, 4, "read"))
        self.assertEqual(decode_selected(0xa4020000000c, 0)["signed_modifier"], 12)
        self.assertEqual(decode_selected(0xa40080000000, 0)["signed_modifier"], -0x80000000)

    def test_immediate_ureg_classes_prevent_address_alias(self):
        # 0x33/0x34 are L3/L4, not I3/I4. Confusing the numeric immediate
        # with an IOP address created a false SPORT-register attribution.
        for code,name in ((0,'R0'),(0x13,'I3'),(0x24,'M4'),(0x33,'L3'),
                          (0x34,'L4'),(0x44,'B4')):
            d=decode_selected((0x1e<<39)|(code<<32)|0xc00,0x123)
            self.assertEqual((d['kind'],d['ureg_code'],d['ureg_name'],d['immediate']),
                             ('type17a',code,name,0xc00))
        self.assertNotEqual(decode_selected(0x0f3400000c00,0)['ureg_name'],'I4')

    def test_type16a_marker_is_data_through_dag_not_an_address(self):
        self.assertEqual(decode_selected(0x9780facef00d, 0x8d1bd), {
            'address': 0x8d1bd, 'word': '9780facef00d',
            'kind': 'type16a_immediate_memory_write', 'memory': 'DM',
            'index': 3, 'modify': 6, 'immediate': 0xfacef00d,
        })
        pm = decode_selected((9 << 44) | (2 << 41) | (5 << 38) |
                             (1 << 37) | 0x12345678, 0)
        self.assertEqual((pm['memory'], pm['index'], pm['modify'], pm['immediate']),
                         ('PM', 10, 13, 0x12345678))

    def test_direct_memory_move_fields(self):
        self.assertEqual(decode_selected(0x1100000024ef,0),{
            'address':0,'word':'1100000024ef','kind':'type10a_direct_move',
            'memory':'DM','direction':'write','ureg_code':0,'ureg_name':'R0',
            'direct_address':0x24ef})
        self.assertEqual(decode_selected(0x1004000b3350,9),{
            'address':9,'word':'1004000b3350','kind':'type10a_direct_move',
            'memory':'DM','direction':'read','ureg_code':4,'ureg_name':'R4',
            'direct_address':0xb3350})

    def test_receive_state_window(self):
        d = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
        window = d["receive_state_window"]
        self.assertEqual([x["address"] for x in window], list(range(0x8d01f, 0x8d0e0)))
        by_address = {x["address"]: x for x in window}
        calls = {x["address"]: x["target"] for x in window if x.get("kind") == "type25a_cjump"}
        self.assertEqual(calls, {0x8d04f: 0x8e189, 0x8d055: 0x8e1a9, 0x8d091: 0x8e189,
                                 0x8d09e: 0x8c3a4, 0x8d0b4: 0x8e1a9,
                                 0x8d0bf: 0x8c813, 0x8d0c3: 0x8d4d7})
        restore = next(x for x in window if x["address"] == 0x8d0ae)
        self.assertEqual((restore["ureg_code"], restore["index"], restore["signed_modifier"]),
                         (14, 6, -9))
        # ADI table 12-3: the completion candidate subtracts three from the
        # state+16 word and performs an unsigned compare against R11 before
        # the GE edge to 0x8d0bc.
        self.assertEqual((by_address[0x8d097]["operation"], by_address[0x8d097]["rn"],
                          by_address[0x8d097]["rx"], by_address[0x8d097]["ry"]),
                         ("ADD", 2, 2, 1))
        self.assertEqual((by_address[0x8d098]["operation"], by_address[0x8d098]["rx"],
                          by_address[0x8d098]["ry"]), ("COMPU", 2, 11))
        self.assertEqual((by_address[0x8d09a]["condition"], by_address[0x8d09a]["target"]),
                         ("GE", 0x8d0bc))
        self.assertEqual((by_address[0x8d096]["operation"], by_address[0x8d096]["rn"],
                          by_address[0x8d096]["rx"]), ("DEC", 0, 2))
        accesses = d["parser_i2_state_accesses"]
        self.assertEqual(accesses, [x for x in window
            if x.get("memory") == "DM" and x.get("index") == 2 and
            ((x.get("kind") == "type15a" and 0 <= x.get("signed_modifier", -1) <= 30) or
             (x.get("kind") == "type4a" and 0 <= x.get("displacement", -1) <= 30))])
        normalized = d["parser_context_accesses"]
        self.assertEqual([(x["state_offset"], x["context_offset"])
                          for x in normalized],
                         [(x.get("signed_modifier", x.get("displacement")),
                           x.get("signed_modifier", x.get("displacement")) + 5)
                          for x in accesses])
        outbound = d["outbound_context_accesses"]
        self.assertEqual({x["context_offset"] for x in outbound},
                         {9, 14, 15, 17, 19, 20, 23, 26, 31, 32, 34, 36})
        self.assertEqual(d["shared_context_offsets"], [15, 17, 19, 23])
        edge = d["candidate_publication_edge"]
        self.assertEqual((edge["callback_context_to_r15"]["source_ureg_name"],
                          edge["callback_context_to_r15"]["destination_ureg_name"]),
                         ("R4", "R15"))
        self.assertEqual((edge["callback_context_to_i1"]["source_ureg_name"],
                          edge["callback_context_to_i1"]["destination_ureg_name"]),
                         ("R15", "I1"))
        self.assertEqual((edge["callback_input_to_i3"]["source_ureg_name"],
                          edge["callback_input_to_i3"]["destination_ureg_name"]),
                         ("R8", "I3"))
        self.assertEqual((edge["state_base"]["source_index"],
                          edge["state_base"]["destination_index"],
                          edge["state_base"]["signed_immediate"]), (1, 2, 5))
        self.assertEqual((edge["header_byte_and_state_read"]["index"],
                          edge["header_byte_and_state_read"]["modify"],
                          edge["header_byte_and_state_read"]["dreg"],
                          edge["header_byte_and_state_read"]["operation"]),
                         (2, 5, 13, "FEXT"))
        self.assertEqual((edge["published_object_base"]["source_index"],
                          edge["published_object_base"]["destination_index"],
                          edge["published_object_base"]["modify"]), (5, 4, 5))
        self.assertEqual([edge[k]["address"] for k in
                          ("state_19_read", "minus_three", "state_16_read", "adjust",
                           "state_19_write_and_unsigned_compare", "ge_edge",
                           "published_r11_write")],
                         [0x8d094, 0x8d095, 0x8d096, 0x8d097, 0x8d098, 0x8d09a, 0x8d0bc])
        self.assertIn("unproved", edge["status"])
        dequeue = d["owned_node_dequeue"]
        self.assertEqual((dequeue["argument_to_list_index"]["source_ureg_name"],
                          dequeue["argument_to_list_index"]["destination_ureg_name"]),
                         ("R4", "I4"))
        self.assertEqual((dequeue["head_link_load"]["direction"],
                          dequeue["head_link_load"]["index"],
                          dequeue["head_link_load"]["modify"],
                          dequeue["head_link_load"]["ureg_name"]),
                         ("read", 4, 5, "I4"))
        self.assertEqual((dequeue["empty_compare"]["operation"],
                          dequeue["empty_compare"]["rx"],
                          dequeue["empty_compare"]["ry"]), ("COMP", 4, 2))
        self.assertEqual((dequeue["empty_branch"]["condition"],
                          dequeue["empty_branch"]["target"]), ("EQ", 0x8e1a2))
        self.assertEqual([(x["direction"], x["index"], x["modify"])
                          for x in dequeue["unlink_writes"]],
                         [("write", 5, 5), ("write", 5, 6)])
        self.assertEqual((dequeue["cleared_link"]["kind"],
                          dequeue["cleared_link"]["immediate"]),
                         ("type16a_immediate_memory_write", 0))
        self.assertIn("dequeue", dequeue["status"])

    def test_transmit_state_window_pins_outbound_frame_writes(self):
        d = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
        window = d["transmit_state_window"]
        self.assertEqual([x["address"] for x in window], list(range(0x8d120, 0x8d200)))
        marker = next(x for x in window if x["address"] == 0x8d1bd)
        self.assertEqual((marker["kind"], marker["memory"], marker["index"],
                          marker["modify"], marker["immediate"]),
                         ("type16a_immediate_memory_write", "DM", 3, 6,
                          0xfacef00d))
        writes = {x["address"]: (x.get("index"), x.get("modify"),
                                  x.get("ureg_code"))
                  for x in window if x.get("kind") == "type3a" and
                  x.get("direction") == "write"}
        self.assertEqual(writes[0x8d1c6], (3, 5, 2))
        self.assertEqual(writes[0x8d1c9], (4, 5, 2))
        self.assertEqual(writes[0x8d1d1], (4, 6, 2))
        self.assertEqual(writes[0x8d1d6], (4, 5, 28))
        self.assertEqual(writes[0x8d1db], (4, 5, 28))
        calls = {x["address"]: x["target"] for x in window
                 if x.get("kind") == "type25a_cjump"}
        self.assertEqual(calls[0x8d13e], 0x8c39c)
        self.assertEqual(calls[0x8d1e4], 0x8c3a4)

    def test_transport_init_pins_two_bounded_regions_and_call_site(self):
        d = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
        window = d["transport_init_window"]
        self.assertEqual([x["address"] for x in window], list(range(0x8d238, 0x8d260)))
        immediates = {x["address"]: x.get("immediate") for x in window}
        self.assertEqual(immediates[0x8d239], 0x000b2042)
        self.assertEqual(immediates[0x8d23a], 128)
        self.assertEqual(immediates[0x8d23b], 0x000b2040)
        self.assertEqual(immediates[0x8d23f], 0x000b2142)
        self.assertEqual(immediates[0x8d240], 128)
        self.assertEqual(immediates[0x8d241], 0x000b2040)
        helpers = {x["address"]: x["target"] for x in window
                   if x.get("kind") == "type25a_cjump"}
        self.assertEqual(helpers[0x8d23c], 0x8ceab)
        self.assertEqual(helpers[0x8d242], 0x8cea0)
        self.assertEqual([(x["address"], x["target"])
                          for x in d["transport_init_references"]],
                         [(0x90930, 0x8d238)])

    def test_apparent_1_to_12_dispatch_is_rejected_model_initializer(self):
        d = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
        refs = d["rejected_model_selector_references"]
        self.assertEqual([x["address"] for x in refs],
                         [0x90fce, 0x91177, 0x9117a, 0x9117d,
                          0x91180, 0x91183, 0x91186])
        self.assertTrue(all(x["target"] == 0x910e0 and x["branch"] == "call"
                            for x in refs))
        window = {x["address"]: x for x in d["rejected_model_selector_window"]}
        self.assertEqual([window[a]["immediate"] for a in
                          (0x91171, 0x91173, 0x91175)],
                         [0x41fcf5c3, 0x3d0183f9, 0x43fa0000])

    def test_paired_transport_state_and_callback_slots(self):
        d = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
        window = d["transport_helper_window"]
        self.assertEqual([x["address"] for x in window], list(range(0x8ce4c, 0x8ceb6)))
        refs = d["transport_state_references"]
        self.assertEqual(len(refs), 53)
        by_address = {(x["address"], x["direct_address"], x["direction"])
                      for x in refs}
        for first, second, left, right in [
            (0x8ce4d, 0x8ce68, 0xb3395, 0xb3389),
            (0x8ce51, 0x8ce6c, 0xb3393, 0xb3387),
            (0x8ce55, 0x8ce70, 0xb3399, 0xb3398),
            (0x8ce57, 0x8ce72, 0xb3397, 0xb3396),
        ]:
            self.assertIn((first, left, "read"), by_address)
            self.assertIn((second, right, "read"), by_address)
        self.assertIn((0x8ce82, 0xb339c, "write"), by_address)
        self.assertIn((0x8ce83, 0xb339d, "write"), by_address)
        self.assertIn((0x8ce88, 0xb339a, "write"), by_address)
        self.assertIn((0x8ce89, 0xb339b, "write"), by_address)
        direct = {(x["address"], x.get("direct_address"), x.get("direction"),
                   x.get("ureg_name")) for x in window
                  if x.get("kind") == "type10a_direct_move"}
        self.assertIn((0x8ce4c, 0x1080, "read", "R1"), direct)
        self.assertIn((0x8ce67, 0x2880, "read", "R1"), direct)

        dispatch = d["spib_interrupt_dispatch"]
        self.assertEqual((dispatch["status_read"]["direct_address"],
                          dispatch["status_read"]["ureg_name"]), (0x2880, "R1"))
        self.assertEqual((dispatch["callback_slot_read"]["direct_address"],
                          dispatch["callback_slot_read"]["ureg_name"]),
                         (0xb339a, "R2"))
        self.assertEqual((dispatch["context_slot_read"]["direct_address"],
                          dispatch["context_slot_read"]["ureg_name"]),
                         (0xb339b, "R4"))
        self.assertEqual((dispatch["callback_target_load"]["direct_address"],
                          dispatch["callback_target_load"]["ureg_name"]),
                         (0xb339a, "I12"))
        self.assertEqual((dispatch["indirect_dispatch"]["kind"],
                          dispatch["indirect_dispatch"]["branch"],
                          dispatch["indirect_dispatch"]["index"],
                          dispatch["indirect_dispatch"]["modify"],
                          dispatch["indirect_dispatch"]["delayed"]),
                         ("type9a_indirect", "jump", 12, 13, True))

    def test_split_register_transfer_fields(self):
        # Source high five bits occupy 42:38, low two 32:31; bit 30 reserved.
        for source in range(128):
            for destination in range(128):
                word = ((0b01110 << 43) | ((source >> 2) << 38) | (31 << 33)
                        | ((source & 3) << 31) | (destination << 23))
                d = decode_selected(word, 0)
                self.assertEqual((d["source_ureg"], d["destination_ureg"], d["condition"]),
                                 (source, destination, "TRUE"))
        for word in (0x78ff02000000, 0x70ff42000000):
            self.assertNotIn("source_ureg", decode_selected(word, 0))
        d = decode_selected(0x703f122201ce, 0)
        self.assertEqual((d["source_ureg"], d["destination_ureg"]), (2, 36))
        self.assertEqual(d["parallel_shift"]["operation"], "OR_LSHIFT")

    def test_saved_interrupt_state_endpoints(self):
        data = (ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes()
        artifact = analyze(data)
        save = next(x for x in artifact["receive_setup_window"] if x["address"] == 0x8d01f)
        self.assertEqual(save["parallel_alu"], {"operation": "PASS", "rn": 14, "rx": 0})
        restore = next(r for r in artifact["interrupt_helper_references"]
                       if r["instruction"]["address"] == 0x8d09e)["context"][3]
        self.assertEqual((restore["source_ureg"], restore["destination_ureg"],
                          restore["compute"], restore["condition"]), (14, 4, 0, "TRUE"))
        self.assertNotIn("parallel_alu", decode_selected(0x013e00121e00, 0))

    def test_receive_interrupt_helper_references(self):
        data = (ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes()
        refs = analyze(data)["interrupt_helper_references"]
        nearby = {r["instruction"]["address"]: r["instruction"]["target"] for r in refs
                  if 0x8cfff <= r["instruction"]["address"] < 0x8d200}
        self.assertEqual(nearby, {0x8d016: 0x8c39c, 0x8d09e: 0x8c3a4,
                                 0x8d13e: 0x8c39c, 0x8d1e4: 0x8c3a4})
        restore = next(r for r in refs if r["instruction"]["address"] == 0x8d09e)
        self.assertEqual(restore["context"][3]["word"], "70ff02000000")
        self.assertTrue(all(len(r["context"]) <= 8 for r in refs))

    def test_interrupt_helper_instructions(self):
        for word, operation in ((0x148200001000, "TST"),
                                (0x142200001000, "CLR"),
                                (0x140200001000, "SET")):
            d = decode_selected(word, 0)
            self.assertEqual((d["bit_operation"], d["sreg_code"], d["mask"]),
                             (operation, 2, 0x1000))
        d = decode_selected(0x013e00042000, 0)
        self.assertEqual((d["operation"], d["rn"], d["rx"], d["ry"]), ("XOR", 0, 0, 0))
        d = decode_selected(0x011a00029000, 0)
        self.assertEqual((d["operation"], d["condition"], d["rn"], d["rx"]),
                         ("INC", "TF", 0, 0))

    def test_float_quotient_helper_compute_fields(self):
        cases = (
            (0x013e000ca180, "FLOAT", 1, 8, 0),
            (0x5ffe818c4010, "RECIPS", 0, 1, 0),
            (0x013e00130301, "FMUL", 3, 0, 1),
            (0x4dfe0e0c9000, "FIX", 0, 0, 0),
            (0x6e3e16140108, "MUL_UUI", 1, 0, 8),
        )
        for word, operation, rn, rx, ry in cases:
            decoded = decode_selected(word, 0)
            self.assertEqual((decoded["operation"], decoded["rn"], decoded["rx"],
                              decoded["ry"]), (operation, rn, rx, ry))

    def test_compiler_jump(self):
        direct = decode_selected(0x18040008c39c, 0x8d016)
        self.assertEqual((direct["kind"], direct["target"], direct["delayed"]),
                         ("type25a_cjump", 0x8c39c, True))
        self.assertEqual(decode_selected(0x184400fffffe, 100)["target"], 98)
        self.assertNotIn("target", decode_selected(0x18050008c39c, 0))

    def test_receive_halfword_shift_fields(self):
        right = decode_selected(0x023e7800f021, 0)
        left = decode_selected(0x023e00081021, 0)
        self.assertEqual((right["operation"], right["rn"], right["rx"], right["shift"]),
                         ("LSHIFT", 2, 1, -16))
        self.assertEqual((left["operation"], left["rn"], left["rx"], left["shift"]),
                         ("OR_LSHIFT", 2, 1, 16))
        parallel = decode_selected(0x6c3ff020021d, 0)["parallel_shift"]
        self.assertEqual(parallel, {"operation": "LSHIFT", "rn": 2, "rx": 1, "ry": 13})
        self.assertEqual(decode_selected(0x0f0dfffffff0, 0)["immediate"], 0xfffffff0)
        self.assertNotIn("operation", decode_selected(0x023e101b1810, 0))

    def test_immediate_field_deposit(self):
        for word, rn, rx, bit, length in (
                (0x023e10191810, 1, 0, 24, 8),
                (0x023e10191014, 1, 4, 16, 8),
                (0x023e2019009c, 9, 12, 0, 16)):
            d = decode_selected(word, 0)
            self.assertEqual((d["operation"], d["rn"], d["rx"], d["bit"], d["length"]),
                             ("OR_FDEP", rn, rx, bit, length))
        d = decode_selected(0x023e10111810, 0)
        self.assertEqual(d["operation"], "FDEP")

    def test_immediate_data_register_bit_operations(self):
        for word, operation, rn, rx, bit in (
                (0x023e00300022, "BCLR", 2, 2, 0),
                (0x023e00310022, "BSET", 2, 2, 0),
                (0x023e00320712, "BTGL", 1, 2, 7),
                (0x023e0033000b, "BTST", 0, 11, 0)):
            decoded = decode_selected(word, 0)
            self.assertEqual(
                (decoded["operation"], decoded["rn"], decoded["rx"], decoded["bit"]),
                (operation, rn, rx, bit),
            )

    def test_memory_move_fields(self):
        read = decode_selected(0x493e00800000, 0)
        self.assertEqual((read["kind"], read["memory"], read["direction"],
                          read["index"], read["modify"], read["ureg_code"]),
                         ("type3a", "DM", "read", 4, 4, 1))
        self.assertFalse(read["post_modify"])
        write = decode_selected(0x57be81000000, 0)
        self.assertEqual((write["direction"], write["index"], write["modify"],
                          write["ureg_code"]), ("write", 3, 6, 2))
        self.assertTrue(write["post_modify"])
        move = decode_selected(0x6c3ff020021d, 0)
        self.assertEqual((move["kind"], move["memory"], move["direction"],
                          move["index"], move["displacement"], move["dreg"]),
                         ("type4a", "DM", "read", 6, -2, 0))
        self.assertEqual(move["compute"], 0x20021d)

    def test_marker_compare_conditions(self):
        for word, rx, ry in ((0x013e0000a081, 8, 1),
                             (0x013e0000a021, 2, 1),
                             (0x013e0000a082, 8, 2)):
            decoded = decode_selected(word, 0)
            self.assertEqual((decoded["operation"], decoded["rx"], decoded["ry"]),
                             ("COMP", rx, ry))
            self.assertEqual(decoded["condition"], "TRUE")
        self.assertEqual(decode_selected(0x07200000009b, 0)["condition"], "NE")
        self.assertEqual(decode_selected(0x07000000009b, 0)["condition"], "EQ")
        self.assertEqual((decode_selected(0x013e0000b081, 0)["operation"],
                          decode_selected(0x013e0000b081, 0)["rx"],
                          decode_selected(0x013e0000b081, 0)["ry"]),
                         ("COMPU", 8, 1))
        self.assertNotIn("operation", decode_selected(0x013e0010a081, 0))

    def test_selected_branch_targets(self):
        self.assertEqual(decode_selected(0x07200000009b, 0x8d03b)["target"], 0x8d0d6)
        self.assertEqual(decode_selected(0x073e04ffff66, 0x8d0d9)["target"], 0x8d03f)
        self.assertEqual(decode_selected(0x063e0008c100, 0x100)["target"], 0x8c100)
        self.assertEqual(decode_selected(0x070000800000, 0x900000)["target"], 0x100000)
        self.assertNotIn("kind", decode_selected(0, 0))

    def test_fixed_add_fields_used_by_transport_initializers(self):
        for address in (0x8cea0, 0x8ceab):
            d = decode_selected(0x013e000012c8, address)
            self.assertEqual((d["operation"], d["rn"], d["rx"], d["ry"]),
                             ("ADD", 2, 12, 8))

    def test_all_if_condition_codes_are_named(self):
        expected = [
          "EQ", "LT", "LE", "AC", "AV", "MV", "MS", "SV", "SZ",
          "FLAG0_IN", "FLAG1_IN", "FLAG2_IN", "FLAG3_IN", "TF", "BM",
          "NOT_LCE", "NE", "GE", "GT", "NOT_AC", "NOT_AV", "NOT_MV",
          "NOT_MS", "NOT_SV", "NOT_SZ", "NOT_FLAG0_IN", "NOT_FLAG1_IN",
          "NOT_FLAG2_IN", "NOT_FLAG3_IN", "NOT_TF", "NBM", "TRUE"]
        for code, name in enumerate(expected):
            word = (6 << 40) | (code << 33)
            self.assertEqual(decode_selected(word, 0)["condition"], name)
        sub = decode_selected(0x013e00002112, 0)
        self.assertEqual((sub["operation"], sub["rn"], sub["rx"], sub["ry"]),
                         ("SUB", 1, 1, 2))

    def test_logical_scan_finds_packed_odd_word_markers(self):
        data = (ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes()
        hits = analyze(data)["logical_marker_instructions"]
        self.assertEqual([h["instruction"]["address"] for h in hits],
                         [0x8cfd3, 0x8cfd4, 0x8d039, 0x8d03c,
                          0x8d0d6, 0x8d1ba, 0x8d1bd, 0x8d1d5])
        self.assertEqual(hits[6]["instruction"]["kind"],
                         "type16a_immediate_memory_write")
        self.assertEqual((hits[6]["instruction"]["memory"],
                          hits[6]["instruction"]["index"],
                          hits[6]["instruction"]["modify"]), ('DM', 3, 6))
        self.assertTrue(all(len(h["context"]) <= 11 for h in hits))
        branches = {i["address"]: i["target"] for h in hits
                    for i in h["context"] if "target" in i}
        self.assertEqual(branches[0x8d03b], 0x8d0d6)
        self.assertEqual(branches[0x8d03e], 0x8d0d6)

    def test_documented_packed_word_vector(self):
        payload = bytes.fromhex("22223333 66661111 44445555 bbbbcccc 0000aaaa 00000000")
        self.assertEqual(unpack_l48(payload, 4),
                         [0x111122223333, 0x444455556666, 0xaaaabbbbcccc, 0])
        with self.assertRaises(ValueError):
            unpack_l48(payload[:-1], 4)

    def test_pinned_markers_and_word_mapping(self):
        data = (ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes()
        hits = analyze(data)["hits"]
        self.assertEqual(len(hits), 4)
        self.assertEqual([h["file_offset"] for h in hits], [0x5e8c, 0x69f0, 0x60fc, 0x6498])
        self.assertEqual([h["loader_word_address"] for h in hits],
                         [0x8cfd4, 0x8d1ba, 0x8d03c, 0x8d0d6])
        self.assertEqual([h["type17a_ureg_code"] for h in hits], [0x1f, 0x1c, 1, 2])
        for hit in hits:
            self.assertEqual(hit["stream"], 0)
            self.assertEqual(hit["block_target"], 0x8c964)
            self.assertEqual(hit["block_kind"], "INIT_L48")
            self.assertEqual(hit["byte_order"], "big")
            self.assertEqual(hit["byte_in_word"], 0)
            self.assertEqual(hit["word_bytes"][:8], hit["marker"][2:])
            self.assertEqual(hit["type17a_immediate"], hit["marker"])
        self.assertEqual([len(s["blocks"]) for s in sharc_boot_stream(data)["streams"]], [85])

    def test_odd_l48_padding_does_not_create_false_final(self):
        payload = bytes.fromhex("22223333 00001111 00000000")
        self.assertEqual(unpack_l48(payload, 1), [0x111122223333])
        for malformed in (payload[:8], payload[:-1] + b"\x01"):
            with self.assertRaises(ValueError):
                unpack_l48(malformed, 1)
        wire = (struct.pack(">III", 5, 1, 0x80000) + payload
                + struct.pack(">III", 2, 3, 0x80001)
                + struct.pack(">III", 0, 0, 0))
        blocks, end = parse_sharc_blocks(wire, 0)
        self.assertEqual([b["tag"] for b in blocks], [5, 2, 0])
        self.assertEqual(blocks[0]["stored_payload_bytes"], 12)
        self.assertEqual(end, len(wire))

    def test_reject_wrong_image(self):
        with self.assertRaises(ValueError):
            analyze(b"not image four")

    def test_loader_rejects_missing_final_and_truncation(self):
        for data in (b"", bytes(11), struct.pack(">III", 5, 2, 0x80000) + bytes(6),
                     struct.pack(">III", 5, 0xffffffff, 0x80000),
                     struct.pack(">III", 1, 4, 0x80000)):
            with self.assertRaises(ValueError):
                parse_sharc_blocks(data, 0)

    def test_loader_checks_padding_and_start(self):
        # One 16-bit word requires two padding bytes before the next header.
        data = struct.pack(">III", 6, 1, 0x80000) + bytes(2)
        with self.assertRaises(ValueError):
            parse_sharc_blocks(data, 0)
        for start in (-1, len(data) + 1):
            with self.assertRaises(ValueError):
                parse_sharc_blocks(data, start)
        full = data + bytes(2) + struct.pack(">III", 0, 0, 0)
        blocks, end = parse_sharc_blocks(full, 0)
        self.assertEqual(len(blocks), 2)
        self.assertEqual(end, len(full))
