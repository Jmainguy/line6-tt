#!/usr/bin/env python3
"""Locate LPC transport constants in pinned SHARC load payloads, offline.

Positions use each block's loader word addressing, not a unified byte map.
Selected instruction fields are decoded; neither live execution nor wiring is proven.
"""
import argparse
import hashlib
import json
from pathlib import Path

from analyze_firmware_corpus import SHARC_TAGS, sharc_boot_stream

IMAGE_SHA256 = "9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b"
MARKERS = (0xFACEF00D, 0xD00FECAF, 0xDEADBEEF)
UREG_NAMES = tuple(
    [f"R{i}" for i in range(16)] + [f"I{i}" for i in range(16)] +
    [f"M{i}" for i in range(16)] + [f"L{i}" for i in range(16)] +
    [f"B{i}" for i in range(16)])
CONDITION_NAMES = (
    "EQ", "LT", "LE", "AC", "AV", "MV", "MS", "SV",
    "SZ", "FLAG0_IN", "FLAG1_IN", "FLAG2_IN", "FLAG3_IN", "TF", "BM", "NOT_LCE",
    "NE", "GE", "GT", "NOT_AC", "NOT_AV", "NOT_MV", "NOT_MS", "NOT_SV",
    "NOT_SZ", "NOT_FLAG0_IN", "NOT_FLAG1_IN", "NOT_FLAG2_IN", "NOT_FLAG3_IN",
    "NOT_TF", "NBM", "TRUE",
)
# Fixed inspection spans, not automatically inferred function boundaries.
RECEIVE_CALLEE_SPANS = ((0x8e189, 0x8e1a9), (0x8e1a9, 0x8e1ba),
                        (0x8c813, 0x8c845), (0x8d4d7, 0x8d4f5),
                        (0x8cabf, 0x8caf1), (0x8c8d0, 0x8c8d7),
                        (0x8c192, 0x8c1b1))
TRANSMIT_STATE_SPAN = (0x8d120, 0x8d200)
TRANSPORT_INIT_SPAN = (0x8d238, 0x8d260)
TRANSPORT_HELPER_SPAN = (0x8ce4c, 0x8ceb6)
TRANSPORT_STATE_RANGE = (0x000b3382, 0x000b339e)
# A superficially attractive 1..12 selector.  Its direct callers prove it is
# model/default initialization, not the transport opcode dispatcher: they load
# literal IEEE-754 values into R0 and the selector into R1 before each call.
REJECTED_MODEL_SELECTOR_SPAN = (0x910e0, 0x91187)
REJECTED_MODEL_SELECTOR_CALLERS = (0x90fce, 0x91177, 0x9117a, 0x9117d,
                                   0x91180, 0x91183, 0x91186)


def unpack_l48(payload: bytes, count: int) -> list[int]:
    """Unpack big-endian 32-bit containers holding low-first 48-bit words.

    ADI CCES Loader and Utilities Manual, table 10-11, packed-words column.
    Odd logical counts include one additional zero 48-bit word.
    """
    if count < 0 or len(payload) != ((count + 1) & ~1) * 6:
        raise ValueError("L48 payload/container length mismatch")
    logical = b"".join(payload[i:i + 4][::-1] for i in range(0, len(payload), 4))
    if any(logical[count * 6:]):
        raise ValueError("L48 padded word is not zero")
    return [int.from_bytes(logical[i:i + 6], "little") for i in range(0, count * 6, 6)]


def decode_selected(word: int, address: int) -> dict:
    """Bounded fields from ADI programming reference 10-13/22/23.

    Unknown instructions remain raw. This is not a full disassembler.
    """
    result = {"address": address, "word": f"{word:012x}"}
    if word >> 24 in (0x180400, 0x184400):
        field = word & 0xffffff
        relative = word >> 24 == 0x184400
        displacement = field - 0x1000000 if field & 0x800000 else field
        result.update(kind="type25a_cjump", relative=relative,
                      target=address + displacement if relative else field,
                      delayed=True)
    elif word >> 44 == 8:
        # Type6a with parallel DAG data move, ADI 10-11.  The shifter
        # immediate fields are identical to the no-memory form below.
        group = (word >> 32) & 1
        operation = (word >> 16) & 63
        amount = (word >> 8) & 255
        result.update(kind="type6a_shift_memory", memory="PM" if group else "DM",
                      index=((word >> 41) & 7) + group * 8,
                      modify=((word >> 38) & 7) + group * 8,
                      direction="write" if (word >> 31) & 1 else "read",
                      dreg=(word >> 23) & 15, shift_code=operation,
                      rn=(word >> 4) & 15, rx=word & 15)
        if operation in (0x10, 0x12):
            field = (((word >> 27) & 15) << 8) | amount
            result.update(operation="FEXT", sign_extend=operation == 0x12,
                          bit=field & 63, length=(field >> 6) & 63)
    elif word >> 40 == 2:
        operation = (word >> 16) & 63
        amount = (word >> 8) & 255
        result.update(kind="type6a_shift_only", shift_code=operation,
                      rn=(word >> 4) & 15, rx=word & 15)
        if operation in (0, 8):
            result.update(operation="LSHIFT" if operation == 0 else "OR_LSHIFT",
                          shift=amount - 256 if amount & 128 else amount)
        elif operation in (0x30, 0x31, 0x32, 0x33):
            # ADSP-214xx Programming Reference, Type 6 immediate shifter:
            # BCLR, BSET and BTGL write Rn; BTST updates flags only.
            result.update(operation={0x30: "BCLR", 0x31: "BSET",
                                     0x32: "BTGL", 0x33: "BTST"}[operation],
                          bit=amount)
        elif operation in (0x11, 0x19):
            field = (((word >> 27) & 15) << 8) | amount
            result.update(operation="FDEP" if operation == 0x11 else "OR_FDEP",
                          bit=field & 63, length=(field >> 6) & 63)
        elif operation in (0x10, 0x12):
            # ADI 214xx table 12-11: immediate form uses upper six
            # opcode bits, 0x40>>2 / 0x48>>2. Same split DATAEX field.
            field = (((word >> 27) & 15) << 8) | amount
            result.update(operation="FEXT", sign_extend=operation == 0x12,
                          bit=field & 63, length=(field >> 6) & 63)
    elif word >> 39 == 0x1e:
        ureg=(word >> 32) & 127
        result.update(kind="type17a", ureg_code=ureg,
                      ureg_name=UREG_NAMES[ureg] if ureg<len(UREG_NAMES) else "unresolved",
                      immediate=word & 0xffffffff)
    elif word >> 40 == 0x14:
        code = (word >> 37) & 7
        result.update(kind="type18a", bit_operation_code=code,
                      bit_operation={0: "SET", 1: "CLR", 4: "TST"}.get(code, "unresolved"),
                      sreg_code=(word >> 32) & 15, mask=word & 0xffffffff)
    elif word >> 40 == 0x16:
        # Type19a immediate index modify/bit-reverse, ADI 10-25.  The
        # destination is encoded as source XOR a three-bit delta.
        source = (word >> 32) & 7
        group = (word >> 38) & 1
        source += group * 8
        destination = source ^ ((word >> 35) & 7)
        immediate = word & 0xffffffff
        result.update(kind="type19a_index_modify",
                      operation="BITREV" if (word >> 39) & 1 else "MODIFY",
                      source_index=source, destination_index=destination,
                      immediate=immediate,
                      signed_immediate=(immediate - 0x100000000
                                        if immediate & 0x80000000 else immediate))
    elif word >> 39 == 2:
        compute = word & 0x7fffff
        result.update(kind="type2a", compute=compute)
        if compute >> 12 in (0x01, 0x02):
            result.update(operation="ADD" if compute >> 12 == 0x01 else "SUB",
                          rn=(compute >> 8) & 15,
                          rx=(compute >> 4) & 15, ry=compute & 15)
        elif compute >> 12 == 0x0a:
            result.update(operation="COMP", rx=(compute >> 4) & 15, ry=compute & 15)
        elif compute >> 12 in (0x29, 0x2a, 0x40, 0x41, 0x42):
            result.update(operation={0x29: "INC", 0x2a: "DEC",
                                     0x40: "AND", 0x41: "OR",
                                     0x42: "XOR"}[compute >> 12],
                          rn=(compute >> 8) & 15, rx=(compute >> 4) & 15, ry=compute & 15)
    elif word >> 40 == 0x04:
        # Type7a conditional compute plus DAG index modify, ADI 10-12.
        group = (word >> 38) & 1
        source = ((word >> 30) & 7) + group * 8
        destination = source ^ ((word >> 24) & 7)
        result.update(kind="type7a_compute_index_modify", source_index=source,
                      destination_index=destination,
                      modify=((word >> 27) & 7) + group * 8,
                      compute=word & 0x7fffff)
    elif word >> 44 == 9:
        # Immediate data to DM/PM through an I/M pair (ADI Type16a), not
        # an immediate address.  Confusing the low word with an address
        # turns the FACEF00D framing sentinel into a fictitious MMIO write.
        group = (word >> 37) & 1
        result.update(kind="type16a_immediate_memory_write",
                      memory="PM" if group else "DM",
                      index=((word >> 41) & 7) + group * 8,
                      modify=((word >> 38) & 7) + group * 8,
                      immediate=word & 0xffffffff)
    elif word >> 45 == 0b101:
        # ADI 214xx 10-21 and 9-56; 21160 diagram 5-8 cross-check.
        group = (word >> 44) & 1
        modifier = word & 0xffffffff
        result.update(kind="type15a", memory="PM" if group else "DM",
                      index=((word >> 41) & 7) + group * 8,
                      direction="write" if (word >> 40) & 1 else "read",
                      long_word=bool((word >> 39) & 1),
                      ureg_code=(word >> 32) & 127,
                      modifier=modifier,
                      signed_modifier=modifier - 0x100000000 if modifier & 0x80000000 else modifier,
                      index_updated=False)
        ureg = result["ureg_code"]
        result["ureg_name"] = UREG_NAMES[ureg] if ureg < len(UREG_NAMES) else "unresolved"
    elif word >> 45 == 2:
        group = (word >> 32) & 1
        result.update(kind="type3a", memory="PM" if group else "DM",
                      direction="write" if (word >> 31) & 1 else "read",
                      index=((word >> 41) & 7) + group * 8,
                      modify=((word >> 38) & 7) + group * 8,
                      post_modify=bool((word >> 44) & 1),
                      long_word=bool((word >> 30) & 1),
                      ureg_code=(word >> 23) & 127, compute=word & 0x7fffff)
        ureg = result["ureg_code"]
        result["ureg_name"] = UREG_NAMES[ureg] if ureg < len(UREG_NAMES) else "unresolved"
    elif word >> 44 == 6:
        group = (word >> 40) & 1
        offset = (word >> 27) & 63
        result.update(kind="type4a", memory="PM" if group else "DM",
                      direction="write" if (word >> 39) & 1 else "read",
                      index=((word >> 41) & 7) + group * 8,
                      post_modify=bool((word >> 38) & 1),
                      displacement=offset - 64 if offset & 32 else offset,
                      dreg=(word >> 23) & 15, compute=word & 0x7fffff)
    elif ((word >> 40) & 0xfc) == 0x10:
        # Type10a direct DM/PM universal-register move, ADI 10-24.
        direction="write" if (word >> 40) & 1 else "read"
        memory="PM" if (word >> 41) & 1 else "DM"
        ureg=(word >> 32)&0xff
        result.update(kind="type10a_direct_move",memory=memory,direction=direction,
                      ureg_code=ureg,
                      ureg_name=UREG_NAMES[ureg] if ureg<len(UREG_NAMES) else "unresolved",
                      direct_address=word&0xffffffff)
    elif word >> 43 == 0b01110 and not (word & (1 << 30)):
        # ADI 214xx reference 10-9; visually cross-checked against the
        # ADI 21160 instruction reference 3-20/21 (same split UREG layout).
        result.update(kind="type5a_register_transfer",
                      source_ureg=(((word >> 38) & 31) << 2) | ((word >> 31) & 3),
                      destination_ureg=(word >> 23) & 127,
                      compute=word & 0x7fffff)
        source, destination = result["source_ureg"], result["destination_ureg"]
        result["source_ureg_name"] = (UREG_NAMES[source]
                                      if source < len(UREG_NAMES) else "unresolved")
        result["destination_ureg_name"] = (UREG_NAMES[destination]
                                           if destination < len(UREG_NAMES) else "unresolved")
    elif word >> 40 in (6, 7):
        relative = word >> 40 == 7
        field = word & 0xffffff
        displacement = field - 0x1000000 if field & 0x800000 else field
        result.update(kind="type8a", relative=relative,
                      target=address + displacement if relative else field,
                      branch="call" if (word >> 39) & 1 else "jump",
                      abort_loop=bool((word >> 38) & 1),
                      delayed=bool((word >> 26) & 1),
                      clear_interrupt=bool((word >> 24) & 1))
    elif word >> 40 == 8:
        # ADI 214xx Type9a indirect form. No runtime target is inferred.
        result.update(kind="type9a_indirect", branch="call" if (word >> 39) & 1 else "jump",
                      abort_loop=bool((word >> 38) & 1),
                      index=8 + ((word >> 30) & 7), modify=8 + ((word >> 27) & 7),
                      delayed=bool((word >> 26) & 1),
                      compute_else=bool((word >> 25) & 1),
                      clear_interrupt=bool((word >> 24) & 1), compute=word & 0x7fffff)
    if "compute" in result:
        compute = result["compute"]
        opcode = compute >> 12
        if opcode in (0x01, 0x02):
            result.update(operation="ADD" if opcode == 0x01 else "SUB",
                          rn=(compute >> 8) & 15,
                          rx=(compute >> 4) & 15, ry=compute & 15)
        elif opcode in (0x0a, 0x0b):
            result.update(operation="COMP" if opcode == 0x0a else "COMPU",
                          rx=(compute >> 4) & 15, ry=compute & 15)
        elif opcode in (0x29, 0x2a, 0x40, 0x41, 0x42):
            result.update(operation={0x29: "INC", 0x2a: "DEC", 0x40: "AND",
                                     0x41: "OR", 0x42: "XOR"}[opcode],
                          rn=(compute >> 8) & 15,
                          rx=(compute >> 4) & 15, ry=compute & 15)
        # Bounded additional operations needed by the stock compiler's
        # integer-quotient helper.  Bits 22:20 select the compute unit and
        # bits 19:12 carry the complete operation opcode (ADI PGR 12-1..6).
        unit = (compute >> 20) & 0x7
        full_opcode = (compute >> 12) & 0xff
        if "operation" not in result and unit == 0:
            float_alu = {
                0x81: "FADD", 0x82: "FSUB", 0x89: "FAVG",
                0x8A: "FCOMP", 0xA1: "FPASS", 0xA2: "FNEG",
                0xB0: "FABS", 0xBD: "SCALB", 0xC4: "RECIPS",
                0xC9: "FIX", 0xCA: "FLOAT", 0xCD: "TRUNC",
                0xD9: "FIX_SCALED", 0xDA: "FLOAT_SCALED",
                0xDD: "TRUNC_SCALED",
            }
            if full_opcode in float_alu:
                result.update(operation=float_alu[full_opcode],
                              rn=(compute >> 8) & 15,
                              rx=(compute >> 4) & 15, ry=compute & 15,
                              data_format="floating_point")
        elif "operation" not in result and unit == 1 and full_opcode == 0x30:
            result.update(operation="FMUL", rn=(compute >> 8) & 15,
                          rx=(compute >> 4) & 15, ry=compute & 15,
                          data_format="floating_point")
        elif "operation" not in result and unit == 1 and full_opcode == 0x40:
            result.update(operation="MUL_UUI", rn=(compute >> 8) & 15,
                          rx=(compute >> 4) & 15, ry=compute & 15,
                          data_format="fixed_point")
        if compute >> 12 == 0x21:
            result["parallel_alu"] = {"operation": "PASS", "rn": (compute >> 8) & 15,
                                      "rx": (compute >> 4) & 15}
        if compute >> 12 in (0x200, 0x220):
            result["parallel_shift"] = {
                "operation": "LSHIFT" if compute >> 12 == 0x200 else "OR_LSHIFT",
                "rn": (compute >> 8) & 15, "rx": (compute >> 4) & 15, "ry": compute & 15,
            }
    if result.get("kind") in ("type2a", "type3a", "type4a", "type8a", "type6a_shift_only",
                              "type6a_shift_memory",
                              "type5a_register_transfer", "type7a_compute_index_modify",
                              "type9a_indirect"):
        condition = (word >> 33) & 31
        result["condition_code"] = condition
        result["condition"] = CONDITION_NAMES[condition]
    return result


def analyze(data: bytes) -> dict:
    digest = hashlib.sha256(data).hexdigest()
    if digest != IMAGE_SHA256:
        raise ValueError("image 4 SHA-256 mismatch")
    layout = sharc_boot_stream(data)
    hits = []
    logical_hits = []
    receive_window = []
    receive_state_window = []
    receive_callee_windows = []
    transmit_state_window = []
    transport_init_window = []
    transport_init_references = []
    transport_helper_window = []
    transport_state_references = []
    entry_window = []
    candidate_entry_references = []
    interrupt_helper_window = []
    interrupt_helper_references = []
    rejected_model_selector_window = []
    rejected_model_selector_references = []
    for stream_index, stream in enumerate(layout["streams"]):
        for block_index, block in enumerate(stream["blocks"]):
            width = SHARC_TAGS[block["tag"]][1]
            if not width:
                continue
            start = block["header_offset"] + 12
            body = data[start:start + block["payload_bytes"]]
            words = (unpack_l48(data[start:start + block["stored_payload_bytes"]],
                               block["word_count"]) if width == 6 else None)
            if words is not None:
                first, end = REJECTED_MODEL_SELECTOR_SPAN
                if block["target"] <= first and block["target"] + len(words) >= end:
                    rejected_model_selector_window = [
                        decode_selected(words[a - block["target"]], a)
                        for a in range(first, end)
                    ]
                first, end = TRANSMIT_STATE_SPAN
                if block["target"] <= first and block["target"] + len(words) >= end:
                    transmit_state_window = [
                        decode_selected(words[a - block["target"]], a)
                        for a in range(first, end)
                    ]
                first, end = TRANSPORT_INIT_SPAN
                if block["target"] <= first and block["target"] + len(words) >= end:
                    transport_init_window = [
                        decode_selected(words[a - block["target"]], a)
                        for a in range(first, end)
                    ]
                first, end = TRANSPORT_HELPER_SPAN
                if block["target"] <= first and block["target"] + len(words) >= end:
                    transport_helper_window = [
                        decode_selected(words[a - block["target"]], a)
                        for a in range(first, end)
                    ]
                for first, end in RECEIVE_CALLEE_SPANS:
                    if block["target"] <= first and block["target"] + len(words) >= end:
                        receive_callee_windows.append({
                            "start": first, "end_exclusive": end,
                            "stream": stream_index, "block": block_index,
                            "instructions": [decode_selected(words[a - block["target"]], a)
                                             for a in range(first, end)],
                        })
                if block["target"] <= 0x8d01f and block["target"] + len(words) >= 0x8d0e0:
                    receive_state_window = [decode_selected(words[a - block["target"]], a)
                                            for a in range(0x8d01f, 0x8d0e0)]
                if block["target"] <= 0x8c39c and block["target"] + len(words) >= 0x8c3ab:
                    interrupt_helper_window = [decode_selected(words[a - block["target"]], a)
                                               for a in range(0x8c39c, 0x8c3ab)]
                if block["target"] <= 0x8cffc and block["target"] + len(words) >= 0x8d00c:
                    entry_window = [decode_selected(words[a - block["target"]], a)
                                    for a in range(0x8cffc, 0x8d00c)]
                if block["target"] <= 0x8d00c and block["target"] + len(words) >= 0x8d03f:
                    receive_window = [decode_selected(words[a - block["target"]], a)
                                      for a in range(0x8d00c, 0x8d03f)]
                for index, word in enumerate(words):
                    decoded = decode_selected(word, block["target"] + index)
                    if (decoded.get("kind") == "type10a_direct_move" and
                            TRANSPORT_STATE_RANGE[0] <= decoded["direct_address"] <
                            TRANSPORT_STATE_RANGE[1]):
                        transport_state_references.append(decoded)
                    if decoded.get("target") in (0x8c39c, 0x8c3a4):
                        interrupt_helper_references.append({
                            "stream": stream_index, "block": block_index,
                            "instruction": decoded,
                            "context": [decode_selected(words[j], block["target"] + j)
                                        for j in range(max(0, index - 4), min(len(words), index + 4))],
                        })
                    if decoded.get("target") == TRANSPORT_INIT_SPAN[0]:
                        transport_init_references.append(decoded)
                    if decoded.get("target") == REJECTED_MODEL_SELECTOR_SPAN[0]:
                        rejected_model_selector_references.append(decoded)
                    if (0x8cfff <= decoded.get("target", -1) < 0x8d010
                            or 0x8cfff <= decoded.get("immediate", -1) < 0x8d010):
                        candidate_entry_references.append(decoded)
                    if decoded.get("immediate") not in MARKERS:
                        continue
                    logical_hits.append({
                        "stream": stream_index, "block": block_index,
                        "instruction": decoded,
                        "context": [decode_selected(words[j], block["target"] + j)
                                    for j in range(max(0, index - 4), min(len(words), index + 7))],
                    })
            for marker in MARKERS:
                for order in ("big", "little"):
                    pattern = marker.to_bytes(4, order)
                    at = body.find(pattern)
                    while at >= 0:
                        word_offset, byte_in_word = divmod(at, width)
                        word_start = word_offset * width
                        hit = {
                            "marker": f"0x{marker:08x}", "byte_order": order,
                            "stream": stream_index, "block": block_index,
                            "block_kind": block["name"],
                            "block_target": block["target"],
                            "file_offset": start + at,
                            "loader_word_address": block["target"] + word_offset,
                            "byte_in_word": byte_in_word,
                            "word_bytes": body[word_start:word_start + width].hex(),
                        }
                        if words is not None and byte_in_word == 0 and word_offset % 2 == 0:
                            # These raw matches occupy the low 32 bits of an even word.
                            instruction = words[word_offset]
                            hit["unpacked_word"] = f"{instruction:012x}"
                            if instruction >> 39 == 0x1e:
                                hit["type17a_ureg_code"] = (instruction >> 32) & 0x7f
                                hit["type17a_immediate"] = f"0x{instruction & 0xffffffff:08x}"
                        hits.append(hit)
                        at = body.find(pattern, at + 1)
    parser_state_accesses = [
        x for x in receive_state_window
        if x.get("memory") == "DM" and x.get("index") == 2 and
        ((x.get("kind") == "type15a" and 0 <= x.get("signed_modifier", -1) <= 30) or
         (x.get("kind") == "type4a" and 0 <= x.get("displacement", -1) <= 30))
    ]
    parser_context_accesses = []
    for access in parser_state_accesses:
        state_offset = access.get("signed_modifier", access.get("displacement"))
        parser_context_accesses.append({**access, "state_offset": state_offset,
                                        "context_offset": state_offset + 5})
    outbound_context_accesses = []
    for access in transmit_state_window:
        if access.get("memory") != "DM" or access.get("index") != 5:
            continue
        offset = access.get("signed_modifier", access.get("displacement"))
        if offset is not None and 0 <= offset <= 40:
            outbound_context_accesses.append({**access, "context_offset": offset})
    inbound_offsets = {x["context_offset"] for x in parser_context_accesses}
    outbound_offsets = {x["context_offset"] for x in outbound_context_accesses}
    dequeue_window = next(x for x in receive_callee_windows if x["start"] == 0x8e189)
    dequeue = {x["address"]: x for x in dequeue_window["instructions"]}
    return {"image_sha256": digest, "scope": "initialized loader block payloads only",
            "interpretation": "raw matches plus unpacked Type16a memory-data and Type17a register immediates; partial context decoding",
            "hits": hits, "logical_marker_instructions": logical_hits,
            "receive_setup_window": receive_window,
            "receive_state_window": receive_state_window,
            "parser_i2_state_accesses": parser_state_accesses,
            "parser_context_accesses": parser_context_accesses,
            "outbound_context_accesses": outbound_context_accesses,
            "shared_context_offsets": sorted(inbound_offsets & outbound_offsets),
            "owned_node_dequeue": {
                "argument_to_list_index": dequeue[0x8e189],
                "head_link_load": dequeue[0x8e18d],
                "empty_compare": dequeue[0x8e18f],
                "empty_branch": dequeue[0x8e190],
                "unlink_writes": [dequeue[a] for a in (0x8e195, 0x8e19a)],
                "cleared_link": dequeue[0x8e19c],
                "nonempty_return": dequeue[0x8e192],
                "empty_return_zero": [dequeue[a] for a in (0x8e1a3, 0x8e1a5)],
                "status": "structural intrusive-list dequeue; node payload meaning unresolved",
            },
            "candidate_publication_edge": {
                "callback_context_to_r15": next(
                    x for x in entry_window if x["address"] == 0x8d004),
                "callback_context_to_i1": next(
                    x for x in entry_window if x["address"] == 0x8d007),
                "callback_input_to_i3": next(
                    x for x in entry_window if x["address"] == 0x8d009),
                "published_object_base": next(
                    x for x in receive_state_window if x["address"] == 0x8d07b),
                "state_base": next(x for x in receive_state_window if x["address"] == 0x8d02e),
                "header_byte_and_state_read": next(
                    x for x in receive_state_window if x["address"] == 0x8d030),
                "state_19_read": next(x for x in receive_state_window if x["address"] == 0x8d094),
                "minus_three": next(x for x in receive_state_window if x["address"] == 0x8d095),
                "state_16_read": next(x for x in receive_state_window if x["address"] == 0x8d096),
                "adjust": next(x for x in receive_state_window if x["address"] == 0x8d097),
                "state_19_write_and_unsigned_compare": next(
                    x for x in receive_state_window if x["address"] == 0x8d098),
                "ge_edge": next(x for x in receive_state_window if x["address"] == 0x8d09a),
                "published_r11_write": next(x for x in receive_state_window if x["address"] == 0x8d0bc),
                "status": "candidate only; state-field meanings and producer exclusion remain unproved",
            },
            "receive_callee_windows": receive_callee_windows,
            "transmit_state_window": transmit_state_window,
            "transport_init_window": transport_init_window,
            "transport_init_references": transport_init_references,
            "transport_helper_window": transport_helper_window,
            "transport_state_references": transport_state_references,
            "spib_interrupt_dispatch": {
                "status_read": next((x for x in transport_helper_window
                                     if x["address"] == 0x8ce67), None),
                "callback_slot_read": next((x for x in transport_helper_window
                                            if x["address"] == 0x8ce74), None),
                "context_slot_read": next((x for x in transport_helper_window
                                           if x["address"] == 0x8ce77), None),
                "callback_target_load": next((x for x in transport_helper_window
                                              if x["address"] == 0x8ce78), None),
                "indirect_dispatch": next((x for x in transport_helper_window
                                           if x["address"] == 0x8ce7b), None),
            },
            "candidate_entry_window": entry_window,
            "candidate_entry_references": candidate_entry_references,
            "interrupt_helper_window": interrupt_helper_window,
            "interrupt_helper_references": interrupt_helper_references,
            "rejected_model_selector_window": rejected_model_selector_window,
            "rejected_model_selector_references": rejected_model_selector_references,
            "rejected_model_selector_reason": "direct callers supply fixed IEEE-754 defaults; not transport-proven",
            "reference_scope": "decoded Type8a/25a targets and Type16a memory-data/Type17a register immediates in initialized L48 blocks only"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(analyze(args.image.read_bytes()), indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    else:
        print(result, end="")
