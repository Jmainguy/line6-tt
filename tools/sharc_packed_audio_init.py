"""Decode the packed L48 audio-init call chain stored in INIT_L32."""
import hashlib
from pathlib import Path

from analyze_firmware_corpus import sharc_boot_stream
from sharc_spdif_references import _decoded
from sharc_transport_markers import IMAGE_SHA256, decode_selected, unpack_l48

PACKED_BLOCK = {"stream": 0, "block": 72, "target": 0x300000,
                "word_count_l32": 2715, "logical_l48_count": 1810}
PACKED_PM_BASE = 0x200000
RUNTIME_ENTRY_PROOF = {
  "sru_initializer_call": 0x90915,
  "sru_initializer_index": 38,
  "startup_owner_call": 0x90918,
  "startup_owner_target": 0x8CBF4,
  "disable_pcgb_call": 0x8CC34,
  "disable_pcgb_target": 0x8CEFA,
  "initial_entry_call": 0x8CC37,
  "initial_entry_index": 0,
  "master_clock_load": 0x8CC3A,
  "master_clock_hz": 12_288_000,
  "sample_rate_load": 0x8CC3B,
  "sample_rate_hz": 48_000,
  "clock_entry_call": 0x8CC3C,
  "clock_entry_index": 534,
  "enable_pcgb_call": 0x8CC43,
  "enable_pcgb_target": 0x8CF01,
  "later_audio_initializer_call": 0x9093C,
  "later_audio_initializer_index": 1671,
  "following_initializer_call": 0x9093F,
  "following_initializer_index": 1767,
}
QUOTIENT_HELPER = {
  "target": 0x8C86B,
  "denominator_to_float": 0x8C86F,
  "reciprocal_seed": 0x8C871,
  "numerator_to_float": 0x8C87F,
  "quotient_multiply": 0x8C881,
  "quotient_to_integer": 0x8C885,
  "verification_multiply": 0x8C886,
  "remainder": 0x8C887,
  "remainder_compare": 0x8C888,
  "correction": 0x8C88A,
}
PCGB_DYNAMIC_CONFIG = {
  "argument_swap": 534,
  "quotient_call": 535,
  "control0_read": 538,
  "enable_mask_load": 539,
  "control0_mask": 540,
  "control0_merge": 541,
  "control0_write": 542,
  "half_ratio": 543,
  "phase": 544,
  "clock_divider": 545,
  "control1_phase_merge": 546,
  "control1_clock_merge": 547,
  "control1_write": 548,
  "pulse_width_pack": 549,
  "pulse_width_write": 550,
}
CALLS = (
  (1743, 0x8E63C, "audio_reset_parent"),
  (1746, 0x8CF17, "pcga_constant_config"),
  (1749, 0x8CF26, "src0_i2s_config"),
  (1752, 0x8CC7A, "active_sru_routes"),
)
TRANSPORT_CALLBACKS = (
  (600, 0x8CFFF, 601, 0x8CE88, "inbound_parser"),
  (605, 0x8D120, 606, 0x8CE82, "outbound_service"),
)
TRANSPORT_CONSTRUCTOR_WINDOW = (534, 607)
PCG_EXTA_ROUTE = {
  "mask_load": 300,
  "source_load": 307,
  "read": 311,
  "clear": 312,
  "merge": 313,
  "write": 314,
  "register": 0x2434,
  "field_mask": 0x1F,
  "source_selector": 0x0D,
  "source": "DAI_PB14_O",
}
PBEN2_INPUT_CONFIG = {
  "register": 0x247A,
  "register_name": "SRU_PBEN2",
  "fields": (
    ("DAI_PB11_PBEN_I", 0, 137, "R1", 0xFFFFFFC0, 172, 174),
    ("DAI_PB12_PBEN_I", 6, 141, "R8", 0xFFFFF03F, 175, 177),
    ("DAI_PB13_PBEN_I", 12, 145, "R15", 0xFFFC0FFF, 178, 180),
    ("DAI_PB14_PBEN_I", 18, 149, "R13", 0xFF03FFFF, 181, 183),
    ("DAI_PB15_PBEN_I", 24, 153, "R11", 0xC0FFFFFF, 184, 186),
  ),
  "later_pin13_read": 369,
  "later_pin13_clear": 370,
  "later_pin13_bit_clear": 371,
  "later_pin13_write": 372,
}
SRU_INITIALIZER = {
  "start_index": 38,
  "return_index": 495,
  "registers": {
    0x2430: ("SRU_CLK0", 0x01FFFFFF, 0x01CE739C),
    0x2431: ("SRU_CLK1", 0x000003FF, 0x0000038B),
    0x2434: ("SRU_CLK4", 0x0000001F, 0x0000000D),
    0x2440: ("SRU_DAT0", 0x3F000FFF, 0x00000006),
    0x2441: ("SRU_DAT1", 0x00000FC0, 0x00000000),
    0x2442: ("SRU_DAT2", 0x0003F000, 0x0000A000),
    0x2450: ("SRU_FS0", 0x01FFFFFF, 0x01CE739C),
    0x2451: ("SRU_FS1", 0x000003FF, 0x0000038E),
    0x2460: ("SRU_PIN0", 0x0FFFFFFF, 0x08A5CE0D),
    0x2461: ("SRU_PIN1", 0x0FFFFFFF, 0x0FDF8B7E),
    0x2462: ("SRU_PIN2", 0x0FFFFFFF, 0x0FDFBF7E),
    0x2463: ("SRU_PIN3", 0x0FFFFFFF, 0x0FDFBF38),
    0x2464: ("SRU_PIN4", 0x0FFFFFFF, 0x0FCEBF7E),
    0x2478: ("SRU_PBEN0", 0x3FFFFFFF, 0x00000000),
    0x2479: ("SRU_PBEN1", 0x3FFFFFFF, 0x00000000),
    0x247A: ("SRU_PBEN2", 0x3FFFFFFF, 0x00000000),
    0x247B: ("SRU_PBEN3", 0x3FFFFFFF, 0x00000000),
  },
}
SRU_INITIALIZER_ROUTES = (
  ("SRU_CLK0", 0, 5, "SPORT0_CLK_I", 0x1C, "PCG_CLKA_O"),
  ("SRU_CLK0", 5, 5, "SPORT1_CLK_I", 0x1C, "PCG_CLKA_O"),
  ("SRU_CLK0", 10, 5, "SPORT2_CLK_I", 0x1C, "PCG_CLKA_O"),
  ("SRU_CLK0", 15, 5, "SPORT3_CLK_I", 0x1C, "PCG_CLKA_O"),
  ("SRU_CLK0", 20, 5, "SPORT4_CLK_I", 0x1C, "PCG_CLKA_O"),
  ("SRU_CLK1", 0, 5, "SRC0_CLK_IP_I", 0x0B, "DAI_PB12_O"),
  ("SRU_CLK1", 5, 5, "SRC0_CLK_OP_I", 0x1C, "PCG_CLKA_O"),
  ("SRU_CLK4", 0, 5, "PCG_EXTA_I", 0x0D, "DAI_PB14_O"),
  ("SRU_DAT0", 0, 6, "SPORT0_DA_I", 0x06, "DAI_PB07_O"),
  ("SRU_DAT0", 6, 6, "SPORT0_DB_I", 0x00, "DAI_PB01_O"),
  ("SRU_DAT0", 24, 6, "SPORT2_DA_I", 0x00, "DAI_PB01_O"),
  ("SRU_DAT1", 6, 6, "SPORT3_DA_I", 0x00, "DAI_PB01_O"),
  ("SRU_DAT2", 12, 6, "SRC0_DAT_IP_I", 0x0A, "DAI_PB11_O"),
  ("SRU_FS0", 0, 5, "SPORT0_FS_I", 0x1C, "PCG_FSA_O"),
  ("SRU_FS0", 5, 5, "SPORT1_FS_I", 0x1C, "PCG_FSA_O"),
  ("SRU_FS0", 10, 5, "SPORT2_FS_I", 0x1C, "PCG_FSA_O"),
  ("SRU_FS0", 15, 5, "SPORT3_FS_I", 0x1C, "PCG_FSA_O"),
  ("SRU_FS0", 20, 5, "SPORT4_FS_I", 0x1C, "PCG_FSA_O"),
  ("SRU_FS1", 0, 5, "SRC0_FS_IP_I", 0x0E, "DAI_PB15_O"),
  ("SRU_FS1", 5, 5, "SRC0_FS_OP_I", 0x1C, "PCG_FSA_O"),
  ("SRU_PIN0", 0, 7, "DAI_PB01_I", 0x0D, "DAI_PB14_O"),
  ("SRU_PIN0", 7, 7, "DAI_PB02_I", 0x1C, "SPORT4_DA_O"),
  ("SRU_PIN0", 14, 7, "DAI_PB03_I", 0x17, "SPORT1_DB_O"),
  ("SRU_PIN0", 21, 7, "DAI_PB04_I", 0x45, "DIT_O"),
  ("SRU_PIN1", 7, 7, "DAI_PB06_I", 0x16, "SPORT1_DA_O"),
  ("SRU_PIN3", 0, 7, "DAI_PB13_I", 0x38, "PCG_CLKA_O"),
  ("SRU_PIN4", 14, 7, "DAI_PB19_I", 0x3A, "PCG_FSA_O"),
)
ENTRY0_ROUTES = (
  (0, 5, 1, 3, 0x2451, "SRU_FS1", 5, 5, "SRC0_FS_OP_I", 0x12, "DAI_PB19_O"),
  (6, 10, 1, 8, 0x2431, "SRU_CLK1", 5, 5, "SRC0_CLK_OP_I", 0x0C, "DAI_PB13_O"),
  (11, 16, 12, 14, 0x2452, "SRU_FS2", 10, 5, "DIT_FS_I", 0x12, "DAI_PB19_O"),
  (17, 21, 12, 19, 0x2432, "SRU_CLK2", 10, 5, "DIT_CLK_I", 0x0C, "DAI_PB13_O"),
  (22, 27, 23, 25, 0x2433, "SRU_CLK3", 25, 5, "DIT_HFCLK_I", 0x0D, "DAI_PB14_O"),
  (28, 33, 29, 31, 0x2444, "SRU_DAT4", 0, 6, "DIT_DAT_I", 0x1D, "SPORT4_DB_O"),
)
PACKED_DIRECT_DATA_ACCESS_INDICES = (
  28, 33, 286, 289, 290, 294, 295, 299, 320, 323, 439, 442,
)
PACKED_DIRECT_PBEN_ACCESS_INDICES = (
  138, 140, 142, 144, 146, 148, 150, 152, 154, 156,
  157, 159, 160, 162, 163, 165, 166, 168, 169, 171,
  172, 174, 175, 177, 178, 180, 181, 183, 184, 186,
  187, 189, 190, 192, 193, 195, 196, 198, 199, 201,
  324, 327, 333, 336, 342, 345, 351, 354,
  360, 363, 369, 372, 378, 381,
)


def _known_bitwise(left, right, operation):
    """Apply AND/OR to (known-mask, known-value) abstract bit vectors."""
    left_mask, left_value = left
    right_mask, right_value = right
    if operation == "AND":
        known_zero = ((left_mask & ~left_value) |
                      (right_mask & ~right_value))
        known_one = ((left_mask & left_value) &
                     (right_mask & right_value))
    elif operation == "OR":
        known_zero = ((left_mask & ~left_value) &
                      (right_mask & ~right_value))
        known_one = ((left_mask & left_value) |
                     (right_mask & right_value))
    else:
        raise ValueError(f"unsupported abstract operation {operation}")
    known_mask = (known_zero | known_one) & 0xFFFFFFFF
    return known_mask, known_one & known_mask


def _abstract_sru_initializer(words):
    """Recover bits made constant by the straight-line SRU initializer."""
    unknown = (0, 0)
    uregs = {}
    peripherals = {}
    instructions = []
    for index in range(SRU_INITIALIZER["start_index"],
                       SRU_INITIALIZER["return_index"] + 1):
        insn = decode_selected(words[index], index)
        instructions.append(insn)
        if insn.get("kind") == "type17a":
            uregs[insn["ureg_name"]] = (0xFFFFFFFF,
                                         insn["immediate"] & 0xFFFFFFFF)
        elif insn.get("kind") == "type10a_direct_move":
            if insn["direction"] == "read":
                uregs[insn["ureg_name"]] = peripherals.get(
                  insn["direct_address"], unknown)
            else:
                peripherals[insn["direct_address"]] = uregs.get(
                  insn["ureg_name"], unknown)
        elif insn.get("operation") in {"AND", "OR"}:
            left = uregs.get(f"R{insn['rx']}", unknown)
            right = uregs.get(f"R{insn['ry']}", unknown)
            uregs[f"R{insn['rn']}"] = _known_bitwise(
              left, right, insn["operation"])
        elif insn.get("operation") == "BCLR":
            mask, value = uregs.get(f"R{insn['rx']}", unknown)
            bit = 1 << insn["bit"]
            uregs[f"R{insn['rn']}"] = (mask | bit, value & ~bit)
    expected_return = instructions[-1]
    if not (expected_return.get("kind") == "type9a_indirect"
            and expected_return.get("branch") == "jump"
            and expected_return.get("delayed") is True):
        raise ValueError("packed SRU initializer return changed")
    recovered = {}
    for address, (name, expected_mask, expected_value) in (
      SRU_INITIALIZER["registers"].items()):
        mask, value = peripherals.get(address, unknown)
        if (mask, value) != (expected_mask, expected_value):
            raise ValueError(f"packed {name} abstract value changed")
        recovered[name] = {
          "register": address,
          "known_mask": mask,
          "known_value": value,
        }
    return recovered


def _entry0_routes(words):
    routes = []
    for (read_index, write_index, mask_index, value_index, register,
         register_name, shift, width, field, selector, source) in ENTRY0_ROUTES:
        sequence = [decode_selected(words[index], index)
                    for index in range(read_index, write_index + 1)]
        read, write = sequence[0], sequence[-1]
        mask_load = decode_selected(words[mask_index], mask_index)
        value_load = decode_selected(words[value_index], value_index)
        mask = (~(((1 << width) - 1) << shift)) & 0xFFFFFFFF
        replacement = selector << shift
        if not (
          read.get("kind") == "type10a_direct_move"
          and read.get("direction") == "read"
          and read.get("direct_address") == register
          and write.get("kind") == "type10a_direct_move"
          and write.get("direction") == "write"
          and write.get("direct_address") == register
          and mask_load.get("kind") == "type17a"
          and mask_load.get("immediate") == mask
          and value_load.get("kind") == "type17a"
          and value_load.get("immediate") == replacement
          and any(item.get("operation") == "AND" for item in sequence)
          and any(item.get("operation") == "OR" for item in sequence)
        ):
            raise ValueError(f"packed entry-0 route changed for {field}")
        routes.append({
          "read_index": read_index,
          "write_index": write_index,
          "mask_index": mask_index,
          "value_index": value_index,
          "register": register,
          "register_name": register_name,
          "field": field,
          "shift": shift,
          "width": width,
          "selector": selector,
          "source": source,
          "instructions": sequence,
        })
    expected_return = decode_selected(words[35], 35)
    if not (expected_return.get("kind") == "type9a_indirect"
            and expected_return.get("branch") == "jump"
            and expected_return.get("delayed") is True):
        raise ValueError("packed entry-0 return changed")
    return routes


def analyze(data):
    if hashlib.sha256(data).hexdigest() != IMAGE_SHA256:
        raise ValueError("expected pinned image 4")
    layout = sharc_boot_stream(data)
    block = layout["streams"][PACKED_BLOCK["stream"]]["blocks"][PACKED_BLOCK["block"]]
    if (block["name"], block["target"], block["word_count"]) != (
      "INIT_L32", PACKED_BLOCK["target"], PACKED_BLOCK["word_count_l32"]):
        raise ValueError("packed audio-init block layout changed")
    start = block["header_offset"] + 12
    body = data[start:start + block["payload_bytes"]]
    if len(body) % 12:
        raise ValueError("packed audio-init payload is not paired L48")
    words = unpack_l48(body, len(body) // 6)
    if len(words) != PACKED_BLOCK["logical_l48_count"]:
        raise ValueError("packed audio-init logical length changed")
    sru_registers = _abstract_sru_initializer(words)
    sru_routes = []
    for register_name, shift, width, field, selector, source in SRU_INITIALIZER_ROUTES:
        register = sru_registers[register_name]
        field_mask = ((1 << width) - 1) << shift
        if register["known_mask"] & field_mask != field_mask:
            raise ValueError(f"packed SRU field is not constant: {field}")
        recovered_selector = ((register["known_value"] >> shift) &
                              ((1 << width) - 1))
        if recovered_selector != selector:
            raise ValueError(f"packed SRU selector changed: {field}")
        sru_routes.append({
          "register_name": register_name,
          "register": register["register"],
          "field": field,
          "shift": shift,
          "width": width,
          "selector": selector,
          "source": source,
        })
    entry0_routes = _entry0_routes(words)
    direct_data_accesses = [
      decode_selected(word, index) for index, word in enumerate(words)
      if 0x2440 <= decode_selected(word, index).get("direct_address", -1) <= 0x2444
    ]
    if [item["address"] for item in direct_data_accesses] != list(
      PACKED_DIRECT_DATA_ACCESS_INDICES):
        raise ValueError("packed direct SRU data-register access set changed")
    direct_pben_accesses = [
      decode_selected(word, index) for index, word in enumerate(words)
      if 0x2478 <= decode_selected(word, index).get("direct_address", -1) <= 0x247B
    ]
    if [item["address"] for item in direct_pben_accesses] != list(
      PACKED_DIRECT_PBEN_ACCESS_INDICES):
        raise ValueError("packed direct SRU PBEN-register access set changed")
    call_chain = []
    for index, target, role in CALLS:
        insn = decode_selected(words[index], index)
        if not (insn.get("kind") == "type25a_cjump" and insn.get("target") == target
                and insn.get("delayed") is True):
            raise ValueError(f"packed audio-init call changed at logical index {index}")
        call_chain.append({"logical_index": index, "target": target, "role": role,
                           "instruction": insn})
    callbacks = []
    for load_index, callback, call_index, setter, role in TRANSPORT_CALLBACKS:
        context = decode_selected(words[load_index - 1], load_index - 1)
        load = decode_selected(words[load_index], load_index)
        call = decode_selected(words[call_index], call_index)
        if not (load.get("kind") == "type17a" and load.get("ureg_name") == "R8" and
                load.get("immediate") == callback):
            raise ValueError(f"packed transport callback changed at {load_index}")
        if not (call.get("kind") == "type25a_cjump" and
                call.get("target") == setter and call.get("delayed") is True):
            raise ValueError(f"packed transport setter changed at {call_index}")
        callbacks.append({"role": role, "callback": callback, "setter": setter,
                          "load_index": load_index, "call_index": call_index,
                          "context_setup": context})
    constructor = [decode_selected(words[index], index)
                   for index in range(*TRANSPORT_CONSTRUCTOR_WINDOW)]
    constructor_by_index = {item["address"]: item for item in constructor}
    transport_object = {
      "window_start": TRANSPORT_CONSTRUCTOR_WINDOW[0],
      "window_end_exclusive": TRANSPORT_CONSTRUCTOR_WINDOW[1],
      "instructions": constructor,
      "argument_swap": constructor_by_index[534],
      "constructor_call": constructor_by_index[535],
      "returned_pointer_capture": constructor_by_index[569],
      "returned_pointer_to_i5": constructor_by_index[571],
      "callback_context_store": constructor_by_index[586],
      "callback_context_load_inbound": constructor_by_index[599],
      "callback_context_load_outbound": constructor_by_index[604],
    }

    route = {key: decode_selected(words[index], index)
             for key, index in PCG_EXTA_ROUTE.items()
             if key in {"mask_load", "source_load", "read", "clear", "merge", "write"}}
    if not (
      route["mask_load"].get("kind") == "type17a"
      and route["mask_load"].get("ureg_name") == "R9"
      and route["mask_load"].get("immediate") == 0xFFFFFFE0
      and route["source_load"].get("kind") == "type17a"
      and route["source_load"].get("ureg_name") == "R10"
      and route["source_load"].get("immediate") == PCG_EXTA_ROUTE["source_selector"]
      and route["read"].get("kind") == "type10a_direct_move"
      and route["read"].get("direction") == "read"
      and route["read"].get("direct_address") == PCG_EXTA_ROUTE["register"]
      and route["clear"].get("operation") == "AND"
      and route["clear"].get("rn") == 2
      and route["clear"].get("rx") == 2
      and route["clear"].get("ry") == 9
      and route["merge"].get("operation") == "OR"
      and route["merge"].get("rn") == 2
      and route["merge"].get("rx") == 2
      and route["merge"].get("ry") == 10
      and route["write"].get("kind") == "type10a_direct_move"
      and route["write"].get("direction") == "write"
      and route["write"].get("direct_address") == PCG_EXTA_ROUTE["register"]
    ):
        raise ValueError("packed PCG_EXTA_I route changed")

    pben2_fields = []
    for field, shift, mask_index, mask_register, mask, read_index, write_index in (
      PBEN2_INPUT_CONFIG["fields"]):
        mask_load = decode_selected(words[mask_index], mask_index)
        read = decode_selected(words[read_index], read_index)
        clear = decode_selected(words[read_index + 1], read_index + 1)
        write = decode_selected(words[write_index], write_index)
        register_number = int(mask_register[1:])
        if not (
          mask_load.get("kind") == "type17a"
          and mask_load.get("ureg_name") == mask_register
          and mask_load.get("immediate") == mask
          and read.get("kind") == "type10a_direct_move"
          and read.get("direction") == "read"
          and read.get("direct_address") == PBEN2_INPUT_CONFIG["register"]
          and clear.get("operation") == "AND"
          and (clear.get("rn"), clear.get("rx"), clear.get("ry")) == (
            2, 2, register_number)
          and write.get("kind") == "type10a_direct_move"
          and write.get("direction") == "write"
          and write.get("direct_address") == PBEN2_INPUT_CONFIG["register"]
        ):
            raise ValueError(f"packed {field} input configuration changed")
        pben2_fields.append({
          "field": field,
          "shift": shift,
          "width": 6,
          "selector": 0,
          "selector_meaning": "LOW (pin output buffer disabled; physical input)",
          "mask_index": mask_index,
          "read_index": read_index,
          "write_index": write_index,
          "instructions": {
            "mask_load": mask_load,
            "read": read,
            "clear": clear,
            "write": write,
          },
        })
    later_pben2 = {name: decode_selected(words[index], index) for name, index in (
      ("read", PBEN2_INPUT_CONFIG["later_pin13_read"]),
      ("clear", PBEN2_INPUT_CONFIG["later_pin13_clear"]),
      ("bit_clear", PBEN2_INPUT_CONFIG["later_pin13_bit_clear"]),
      ("write", PBEN2_INPUT_CONFIG["later_pin13_write"]),
    )}
    if not (
      later_pben2["read"].get("direct_address") == PBEN2_INPUT_CONFIG["register"]
      and later_pben2["clear"].get("operation") == "AND"
      and (later_pben2["clear"].get("rn"), later_pben2["clear"].get("rx"),
           later_pben2["clear"].get("ry")) == (2, 2, 15)
      and later_pben2["bit_clear"].get("operation") == "BCLR"
      and later_pben2["bit_clear"].get("bit") == 12
      and later_pben2["write"].get("direct_address") == PBEN2_INPUT_CONFIG["register"]
    ):
        raise ValueError("packed later DAI-PB13 direction clear changed")
    all_pben2_accesses = [
      decode_selected(word, index) for index, word in enumerate(words)
      if decode_selected(word, index).get("direct_address") == PBEN2_INPUT_CONFIG["register"]
    ]
    expected_pben2_accesses = [
      index for item in PBEN2_INPUT_CONFIG["fields"] for index in (item[5], item[6])
    ] + [PBEN2_INPUT_CONFIG["later_pin13_read"], PBEN2_INPUT_CONFIG["later_pin13_write"]]
    if [item["address"] for item in all_pben2_accesses] != expected_pben2_accesses:
        raise ValueError("packed SRU_PBEN2 access set changed")
    pben2_input_config = {
      "register": PBEN2_INPUT_CONFIG["register"],
      "register_name": PBEN2_INPUT_CONFIG["register_name"],
      "fields": pben2_fields,
      "later_write": {
        "affected_field": "DAI_PB13_PBEN_I",
        "selector": 0,
        "instructions": later_pben2,
      },
      "all_direct_access_indices": expected_pben2_accesses,
      "dai_pb14_direction_after_sru_initializer": "physical input",
      "dai_pb14_output_buffer_enabled": False,
      "conclusion": "at completion of the directly called SRU initializer, DAI_PB14 supplies an external board signal to PCG_EXTA_I; this code does not drive that pin from the SHARC",
    }

    main = {item["address"]: item for item in _decoded(data)}
    main_direct_data_accesses = [item for item in main.values()
      if 0x2440 <= item.get("direct_address", -1) <= 0x2444]
    if main_direct_data_accesses:
        raise ValueError("unexpected main-program direct SRU data-register access")
    main_direct_pben_accesses = [item for item in main.values()
      if 0x2478 <= item.get("direct_address", -1) <= 0x247B]
    if main_direct_pben_accesses:
        raise ValueError("unexpected main-program direct SRU PBEN-register access")
    sru_initializer_call = main[RUNTIME_ENTRY_PROOF["sru_initializer_call"]]
    startup_owner_call = main[RUNTIME_ENTRY_PROOF["startup_owner_call"]]
    disable_pcgb_call = main[RUNTIME_ENTRY_PROOF["disable_pcgb_call"]]
    initial_call = main[RUNTIME_ENTRY_PROOF["initial_entry_call"]]
    master_clock_load = main[RUNTIME_ENTRY_PROOF["master_clock_load"]]
    sample_rate_load = main[RUNTIME_ENTRY_PROOF["sample_rate_load"]]
    clock_call = main[RUNTIME_ENTRY_PROOF["clock_entry_call"]]
    enable_pcgb_call = main[RUNTIME_ENTRY_PROOF["enable_pcgb_call"]]
    later_audio_initializer_call = main[RUNTIME_ENTRY_PROOF["later_audio_initializer_call"]]
    following_initializer_call = main[RUNTIME_ENTRY_PROOF["following_initializer_call"]]
    if not (
      sru_initializer_call.get("kind") == "type25a_cjump"
      and sru_initializer_call.get("delayed") is True
      and sru_initializer_call.get("target") == (
        PACKED_PM_BASE + RUNTIME_ENTRY_PROOF["sru_initializer_index"])
      and startup_owner_call.get("kind") == "type25a_cjump"
      and startup_owner_call.get("target") == RUNTIME_ENTRY_PROOF["startup_owner_target"]
      and disable_pcgb_call.get("kind") == "type25a_cjump"
      and disable_pcgb_call.get("target") == RUNTIME_ENTRY_PROOF["disable_pcgb_target"]
      and initial_call.get("kind") == "type25a_cjump"
      and initial_call.get("delayed") is True
      and initial_call.get("target") == (
        PACKED_PM_BASE + RUNTIME_ENTRY_PROOF["initial_entry_index"])
      and master_clock_load.get("kind") == "type17a"
      and master_clock_load.get("ureg_name") == "R8"
      and master_clock_load.get("immediate") == RUNTIME_ENTRY_PROOF["master_clock_hz"]
      and sample_rate_load.get("kind") == "type17a"
      and sample_rate_load.get("ureg_name") == "R4"
      and sample_rate_load.get("immediate") == RUNTIME_ENTRY_PROOF["sample_rate_hz"]
      and clock_call.get("kind") == "type25a_cjump"
      and clock_call.get("delayed") is True
      and clock_call.get("target") == (
        PACKED_PM_BASE + RUNTIME_ENTRY_PROOF["clock_entry_index"])
      and enable_pcgb_call.get("kind") == "type25a_cjump"
      and enable_pcgb_call.get("target") == RUNTIME_ENTRY_PROOF["enable_pcgb_target"]
      and later_audio_initializer_call.get("kind") == "type25a_cjump"
      and later_audio_initializer_call.get("target") == (
        PACKED_PM_BASE + RUNTIME_ENTRY_PROOF["later_audio_initializer_index"])
      and following_initializer_call.get("kind") == "type25a_cjump"
      and following_initializer_call.get("target") == (
        PACKED_PM_BASE + RUNTIME_ENTRY_PROOF["following_initializer_index"])
    ):
        raise ValueError("packed runtime entry sequence changed")
    runtime_entry_proof = {
      **RUNTIME_ENTRY_PROOF,
      "packed_pm_base": PACKED_PM_BASE,
      "master_clock_per_sample": (
        RUNTIME_ENTRY_PROOF["master_clock_hz"]
        // RUNTIME_ENTRY_PROOF["sample_rate_hz"]),
      "instructions": {
        "sru_initializer_call": sru_initializer_call,
        "startup_owner_call": startup_owner_call,
        "disable_pcgb_call": disable_pcgb_call,
        "initial_entry_call": initial_call,
        "master_clock_load": master_clock_load,
        "sample_rate_load": sample_rate_load,
        "clock_entry_call": clock_call,
        "enable_pcgb_call": enable_pcgb_call,
        "later_audio_initializer_call": later_audio_initializer_call,
        "following_initializer_call": following_initializer_call,
      },
    }

    helper = {name: main[address] for name, address in QUOTIENT_HELPER.items()
              if name != "target"}
    if not (
      helper["denominator_to_float"].get("operation") == "FLOAT"
      and (helper["denominator_to_float"].get("rn"),
           helper["denominator_to_float"].get("rx")) == (1, 8)
      and helper["reciprocal_seed"].get("operation") == "RECIPS"
      and (helper["reciprocal_seed"].get("rn"),
           helper["reciprocal_seed"].get("rx")) == (0, 1)
      and helper["numerator_to_float"].get("operation") == "FLOAT"
      and (helper["numerator_to_float"].get("rn"),
           helper["numerator_to_float"].get("rx")) == (1, 4)
      and helper["quotient_multiply"].get("operation") == "FMUL"
      and (helper["quotient_multiply"].get("rn"),
           helper["quotient_multiply"].get("rx"),
           helper["quotient_multiply"].get("ry")) == (0, 0, 1)
      and helper["quotient_to_integer"].get("operation") == "FIX"
      and (helper["quotient_to_integer"].get("rn"),
           helper["quotient_to_integer"].get("rx")) == (0, 0)
      and helper["verification_multiply"].get("operation") == "MUL_UUI"
      and (helper["verification_multiply"].get("rn"),
           helper["verification_multiply"].get("rx"),
           helper["verification_multiply"].get("ry")) == (1, 0, 8)
      and helper["remainder"].get("operation") == "SUB"
      and (helper["remainder"].get("rn"), helper["remainder"].get("rx"),
           helper["remainder"].get("ry")) == (1, 4, 1)
      and helper["remainder_compare"].get("operation") == "COMP"
      and (helper["remainder_compare"].get("rx"),
           helper["remainder_compare"].get("ry")) == (1, 8)
      and helper["correction"].get("operation") == "INC"
      and helper["correction"].get("condition") == "EQ"
    ):
        raise ValueError("stock clock quotient helper changed")
    quotient = RUNTIME_ENTRY_PROOF["master_clock_hz"] // RUNTIME_ENTRY_PROOF["sample_rate_hz"]
    quotient_helper = {
      **QUOTIENT_HELPER,
      "numerator_register_after_swap": "R4",
      "denominator_register_after_swap": "R8",
      "exact_input_quotient": quotient,
      "instructions": helper,
    }

    pcgb_insns = {name: decode_selected(words[index], index)
                  for name, index in PCGB_DYNAMIC_CONFIG.items()}
    if not (
      pcgb_insns["quotient_call"].get("target") == QUOTIENT_HELPER["target"]
      and pcgb_insns["control0_read"].get("direct_address") == 0x24C2
      and pcgb_insns["enable_mask_load"].get("immediate") == 0xC0000000
      and pcgb_insns["control0_mask"].get("operation") == "AND"
      and (pcgb_insns["control0_mask"].get("rn"),
           pcgb_insns["control0_mask"].get("rx"),
           pcgb_insns["control0_mask"].get("ry")) == (1, 1, 2)
      and pcgb_insns["control0_merge"].get("operation") == "OR"
      and (pcgb_insns["control0_merge"].get("rn"),
           pcgb_insns["control0_merge"].get("rx"),
           pcgb_insns["control0_merge"].get("ry")) == (1, 0, 1)
      and pcgb_insns["control0_write"].get("direct_address") == 0x24C2
      and pcgb_insns["half_ratio"].get("operation") == "LSHIFT"
      and pcgb_insns["half_ratio"].get("shift") == -1
      and pcgb_insns["phase"].get("operation") == "LSHIFT"
      and pcgb_insns["phase"].get("shift") == -7
      and pcgb_insns["clock_divider"].get("operation") == "LSHIFT"
      and pcgb_insns["clock_divider"].get("shift") == -6
      and pcgb_insns["control1_phase_merge"].get("operation") == "OR_LSHIFT"
      and pcgb_insns["control1_phase_merge"].get("shift") == 20
      and pcgb_insns["control1_clock_merge"].get("operation") == "OR"
      and pcgb_insns["control1_write"].get("direct_address") == 0x24C3
      and pcgb_insns["pulse_width_pack"].get("operation") == "LSHIFT"
      and pcgb_insns["pulse_width_pack"].get("shift") == 16
      and pcgb_insns["pulse_width_write"].get("direct_address") == 0x24C4
    ):
        raise ValueError("packed dynamic PCG B configuration changed")
    pcgb_dynamic_config = {
      "instructions": pcgb_insns,
      "input_master_clock_hz": RUNTIME_ENTRY_PROOF["master_clock_hz"],
      "input_sample_rate_hz": RUNTIME_ENTRY_PROOF["sample_rate_hz"],
      "computed_ratio": quotient,
      "pcg_ctlb0_before_enable": quotient,
      "pcg_ctlb0_after_enable": 0xC0000000 | quotient,
      "pcg_ctlb1": 0xC0000000 | ((quotient >> 7) << 20) | (quotient >> 6),
      "pcg_pw1_at_entry_return": (quotient >> 1) << 16,
      "frame_sync_divider": quotient,
      "clock_divider": quotient >> 6,
      "serial_clocks_per_frame": quotient // (quotient >> 6),
      "frame_sync_phase_input_clocks": quotient >> 7,
      "frame_sync_pulse_width_input_clocks": quotient >> 1,
      "clock_and_frame_sync_enabled_by_following_call": True,
      "clock_and_frame_sync_source": "PCG_EXTB_I",
      "later_startup_reset": {
        "main_call": RUNTIME_ENTRY_PROOF["later_audio_initializer_call"],
        "packed_entry_index": RUNTIME_ENTRY_PROOF["later_audio_initializer_index"],
        "pcg_zero_call_index": 1743,
        "pcga_config_call_index": 1746,
        "conclusion": "the parameterized PCG-B setup is temporary in this startup order; the later audio initializer zeros all PCGs then configures PCG A",
      },
    }
    src_sequence = []
    for load_at, write_at, value in ((0x8CF26, 0x8CF27, 0x404),
                                     (0x8CF28, 0x8CF29, 0x8404)):
        load, write = main[load_at], main[write_at]
        if not (load.get("kind") == "type17a" and load.get("ureg_name") == "I4"
                and load.get("immediate") == value):
            raise ValueError(f"SRC0 constant changed at {load_at:#x}")
        if not (write.get("kind") == "type10a_direct_move" and
                write.get("direction") == "write" and write.get("memory") == "DM" and
                write.get("ureg_name") == "I4" and write.get("direct_address") == 0x2490):
            raise ValueError(f"SRCCTL0 write changed at {write_at:#x}")
        src_sequence.append({"load_at": load_at, "write_at": write_at, "value": value})
    configured, enabled = (x["value"] for x in src_sequence)
    return {
      "image_sha256": IMAGE_SHA256,
      "packed_block": PACKED_BLOCK,
      "runtime_entry_proof": runtime_entry_proof,
      "quotient_helper": quotient_helper,
      "pcgb_dynamic_config": pcgb_dynamic_config,
      "call_chain": call_chain,
      "transport_callbacks": callbacks,
      "transport_object_constructor": transport_object,
      "sru_initializer": {
        "packed_start_index": SRU_INITIALIZER["start_index"],
        "packed_return_index": SRU_INITIALIZER["return_index"],
        "direct_main_call": RUNTIME_ENTRY_PROOF["sru_initializer_call"],
        "registers": sru_registers,
        "constant_routes": sru_routes,
        "scope": "bits made constant by the directly called straight-line initializer; later startup code can replace them",
      },
      "entry0_routes": {
        "packed_start_index": 0,
        "packed_return_index": 35,
        "direct_main_call": RUNTIME_ENTRY_PROOF["initial_entry_call"],
        "constant_routes": entry0_routes,
        "src0_input_bus": {
          "data": "DAI_PB11_O",
          "clock": "DAI_PB12_O",
          "frame_sync": "DAI_PB15_O",
        },
        "src0_output_timing_after_entry": {
          "clock": "DAI_PB13_O",
          "frame_sync": "DAI_PB19_O",
        },
        "spdif_transmit": {
          "data": "SPORT4_DB_O",
          "clock": "DAI_PB13_O",
          "frame_sync": "DAI_PB19_O",
          "high_frequency_clock": "DAI_PB14_O",
        },
        "all_packed_direct_sru_data_access_indices": list(
          PACKED_DIRECT_DATA_ACCESS_INDICES),
        "main_program_direct_sru_data_access_count": len(
          main_direct_data_accesses),
        "constant_src0_data_output_consumer_found": False,
        "unresolved": "no constant SRU consumer of SRC0_DAT_OP was proven in these two packed entries",
      },
      "pcg_exta_route": {**PCG_EXTA_ROUTE, "instructions": route},
      "pben2_input_config": pben2_input_config,
      "direct_pben_inventory": {
        "register_range": [0x2478, 0x247B],
        "packed_access_indices": list(PACKED_DIRECT_PBEN_ACCESS_INDICES),
        "packed_access_count": len(direct_pben_accesses),
        "last_packed_access_index": PACKED_DIRECT_PBEN_ACCESS_INDICES[-1],
        "main_program_access_count": len(main_direct_pben_accesses),
        "initializer_return_index": SRU_INITIALIZER["return_index"],
        "initializer_final_known_values": {
          name: sru_registers[name] for name in (
            "SRU_PBEN0", "SRU_PBEN1", "SRU_PBEN2", "SRU_PBEN3")
        },
        "direct_physical_output_enable_found": False,
        "conclusion": "all direct PBEN accesses are exhausted by packed index 381; the directly called initializer returns at 495 with every PBEN field known LOW, and initialized main PM has no direct PBEN access",
        "scope": "direct-address instructions only; arithmetic synthesis followed by an indirect peripheral write is not excluded",
      },
      "src0_sequence": src_sequence,
      "src0_input_format": "I2S" if ((configured >> 2) & 0x7) == 1 else "other",
      "src0_output_format": "I2S" if ((configured >> 10) & 0x3) == 1 else "other",
      "src0_enabled_on_second_write": bool(enabled & (1 << 15)),
      "caveats": [
        "the boot-loader mapping mechanism remains unresolved, but exact direct calls to packed logical indexes prove runtime PM placement and entry",
        "static reachability proves execution during this initializer, not current live register state",
        "DAI_PB14 is proven configured as a physical input; the board component and frequency driving it remain unresolved",
        "the parameterized PCG-B setup is later reset in stock startup and is evidence of reusable machinery, not the final active audio clock",
        "SRC0 input data/clock/frame-sync and output timing routes are decoded, but a constant SRU consumer of SRC0_DAT_OP remains unproved",
        "no direct physical pin-buffer enable exists in initialized main PM or the complete packed program; a synthesized indirect PBEN address is not excluded",
      ],
    }


if __name__ == "__main__":
    import json
    root = Path(__file__).resolve().parents[1]
    print(json.dumps(analyze((root / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes()), indent=2))
