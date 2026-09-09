import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sharc_packed_audio_init import analyze


def test_packed_audio_init_order_and_src0_i2s_enable():
    result = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
    assert result["packed_block"] == {"stream": 0, "block": 72, "target": 0x300000,
      "word_count_l32": 2715, "logical_l48_count": 1810}
    runtime = result["runtime_entry_proof"]
    assert runtime["packed_pm_base"] == 0x200000
    assert runtime["master_clock_per_sample"] == 256
    assert (runtime["initial_entry_call"], runtime["initial_entry_index"],
            runtime["clock_entry_call"], runtime["clock_entry_index"]) == (
              0x8CC37, 0, 0x8CC3C, 534)
    assert (runtime["master_clock_load"], runtime["master_clock_hz"],
            runtime["sample_rate_load"], runtime["sample_rate_hz"]) == (
              0x8CC3A, 12_288_000, 0x8CC3B, 48_000)
    proof = runtime["instructions"]
    assert proof["sru_initializer_call"]["target"] == 0x200026
    assert proof["initial_entry_call"]["target"] == 0x200000
    assert (proof["master_clock_load"]["ureg_name"],
            proof["master_clock_load"]["immediate"]) == ("R8", 12_288_000)
    assert (proof["sample_rate_load"]["ureg_name"],
            proof["sample_rate_load"]["immediate"]) == ("R4", 48_000)
    assert proof["clock_entry_call"]["target"] == 0x200216
    assert proof["startup_owner_call"]["target"] == 0x8CBF4
    assert proof["disable_pcgb_call"]["target"] == 0x8CEFA
    assert proof["enable_pcgb_call"]["target"] == 0x8CF01
    assert proof["later_audio_initializer_call"]["target"] == 0x200687
    assert proof["following_initializer_call"]["target"] == 0x2006E7
    sru = result["sru_initializer"]
    assert (sru["packed_start_index"], sru["packed_return_index"],
            sru["direct_main_call"]) == (38, 495, 0x90915)
    assert sru["registers"]["SRU_PBEN2"] == {
      "register": 0x247A,
      "known_mask": 0x3FFFFFFF,
      "known_value": 0,
    }
    routes = {route["field"]: route for route in sru["constant_routes"]}
    assert [(routes[f"SPORT{sport}_CLK_I"]["selector"],
             routes[f"SPORT{sport}_FS_I"]["selector"])
            for sport in range(5)] == [(0x1C, 0x1C)] * 5
    assert (routes["SRC0_DAT_IP_I"]["source"],
            routes["SRC0_CLK_IP_I"]["source"],
            routes["SRC0_FS_IP_I"]["source"]) == (
              "DAI_PB11_O", "DAI_PB12_O", "DAI_PB15_O")
    assert (routes["SRC0_CLK_OP_I"]["source"],
            routes["SRC0_FS_OP_I"]["source"]) == (
              "PCG_CLKA_O", "PCG_FSA_O")
    assert (routes["DAI_PB13_I"]["source"],
            routes["DAI_PB19_I"]["source"]) == (
              "PCG_CLKA_O", "PCG_FSA_O")
    entry0 = result["entry0_routes"]
    assert (entry0["packed_start_index"], entry0["packed_return_index"],
            entry0["direct_main_call"]) == (0, 35, 0x8CC37)
    assert entry0["src0_input_bus"] == {
      "data": "DAI_PB11_O",
      "clock": "DAI_PB12_O",
      "frame_sync": "DAI_PB15_O",
    }
    assert entry0["src0_output_timing_after_entry"] == {
      "clock": "DAI_PB13_O",
      "frame_sync": "DAI_PB19_O",
    }
    assert entry0["spdif_transmit"] == {
      "data": "SPORT4_DB_O",
      "clock": "DAI_PB13_O",
      "frame_sync": "DAI_PB19_O",
      "high_frequency_clock": "DAI_PB14_O",
    }
    assert entry0["all_packed_direct_sru_data_access_indices"] == [
      28, 33, 286, 289, 290, 294, 295, 299, 320, 323, 439, 442]
    assert entry0["main_program_direct_sru_data_access_count"] == 0
    assert entry0["constant_src0_data_output_consumer_found"] is False
    helper = result["quotient_helper"]
    assert helper["target"] == 0x8C86B
    assert helper["exact_input_quotient"] == 256
    assert helper["numerator_register_after_swap"] == "R4"
    assert helper["denominator_register_after_swap"] == "R8"
    assert [helper["instructions"][name]["operation"] for name in (
      "denominator_to_float", "reciprocal_seed", "numerator_to_float",
      "quotient_multiply", "quotient_to_integer", "verification_multiply",
      "remainder", "remainder_compare", "correction")] == [
        "FLOAT", "RECIPS", "FLOAT", "FMUL", "FIX", "MUL_UUI", "SUB",
        "COMP", "INC"]
    pcgb = result["pcgb_dynamic_config"]
    assert pcgb["computed_ratio"] == 256
    assert pcgb["pcg_ctlb0_before_enable"] == 0x00000100
    assert pcgb["pcg_ctlb0_after_enable"] == 0xC0000100
    assert pcgb["pcg_ctlb1"] == 0xC0200004
    assert pcgb["pcg_pw1_at_entry_return"] == 0x00800000
    assert (pcgb["frame_sync_divider"], pcgb["clock_divider"],
            pcgb["serial_clocks_per_frame"],
            pcgb["frame_sync_phase_input_clocks"],
            pcgb["frame_sync_pulse_width_input_clocks"]) == (256, 4, 64, 2, 128)
    assert pcgb["clock_and_frame_sync_source"] == "PCG_EXTB_I"
    assert pcgb["later_startup_reset"] == {
      "main_call": 0x9093C,
      "packed_entry_index": 1671,
      "pcg_zero_call_index": 1743,
      "pcga_config_call_index": 1746,
      "conclusion": "the parameterized PCG-B setup is temporary in this startup order; the later audio initializer zeros all PCGs then configures PCG A",
    }
    assert [(x["logical_index"], x["target"], x["role"]) for x in result["call_chain"]] == [
      (1743, 0x8E63C, "audio_reset_parent"),
      (1746, 0x8CF17, "pcga_constant_config"),
      (1749, 0x8CF26, "src0_i2s_config"),
      (1752, 0x8CC7A, "active_sru_routes")]
    assert result["src0_sequence"] == [
      {"load_at": 0x8CF26, "write_at": 0x8CF27, "value": 0x404},
      {"load_at": 0x8CF28, "write_at": 0x8CF29, "value": 0x8404}]
    assert result["src0_input_format"] == "I2S"
    assert result["src0_output_format"] == "I2S"
    assert result["src0_enabled_on_second_write"] is True
    route = result["pcg_exta_route"]
    assert (route["register"], route["field_mask"], route["source_selector"],
            route["source"]) == (0x2434, 0x1F, 0x0D, "DAI_PB14_O")
    instructions = route["instructions"]
    assert instructions["mask_load"]["immediate"] == 0xFFFFFFE0
    assert instructions["source_load"]["immediate"] == 0x0D
    assert (instructions["read"]["direction"], instructions["read"]["direct_address"]) == (
      "read", 0x2434)
    assert (instructions["clear"]["operation"], instructions["clear"]["ry"]) == ("AND", 9)
    assert (instructions["merge"]["operation"], instructions["merge"]["ry"]) == ("OR", 10)
    assert (instructions["write"]["direction"], instructions["write"]["direct_address"]) == (
      "write", 0x2434)
    pben2 = result["pben2_input_config"]
    assert (pben2["register"], pben2["register_name"],
            pben2["dai_pb14_direction_after_sru_initializer"],
            pben2["dai_pb14_output_buffer_enabled"]) == (
              0x247A, "SRU_PBEN2", "physical input", False)
    assert [(field["field"], field["shift"], field["width"], field["selector"])
            for field in pben2["fields"]] == [
      ("DAI_PB11_PBEN_I", 0, 6, 0),
      ("DAI_PB12_PBEN_I", 6, 6, 0),
      ("DAI_PB13_PBEN_I", 12, 6, 0),
      ("DAI_PB14_PBEN_I", 18, 6, 0),
      ("DAI_PB15_PBEN_I", 24, 6, 0),
    ]
    assert pben2["all_direct_access_indices"] == [
      172, 174, 175, 177, 178, 180, 181, 183, 184, 186, 369, 372]
    assert pben2["later_write"]["affected_field"] == "DAI_PB13_PBEN_I"
    assert pben2["later_write"]["instructions"]["bit_clear"]["bit"] == 12
    pben = result["direct_pben_inventory"]
    assert pben["register_range"] == [0x2478, 0x247B]
    assert pben["packed_access_indices"] == [
      138, 140, 142, 144, 146, 148, 150, 152, 154, 156,
      157, 159, 160, 162, 163, 165, 166, 168, 169, 171,
      172, 174, 175, 177, 178, 180, 181, 183, 184, 186,
      187, 189, 190, 192, 193, 195, 196, 198, 199, 201,
      324, 327, 333, 336, 342, 345, 351, 354,
      360, 363, 369, 372, 378, 381,
    ]
    assert (pben["packed_access_count"], pben["last_packed_access_index"],
            pben["main_program_access_count"],
            pben["initializer_return_index"]) == (54, 381, 0, 495)
    assert pben["direct_physical_output_enable_found"] is False
    assert {name: (state["known_mask"], state["known_value"])
            for name, state in pben["initializer_final_known_values"].items()} == {
      "SRU_PBEN0": (0x3FFFFFFF, 0),
      "SRU_PBEN1": (0x3FFFFFFF, 0),
      "SRU_PBEN2": (0x3FFFFFFF, 0),
      "SRU_PBEN3": (0x3FFFFFFF, 0),
    }
    callbacks = {x["role"]: x for x in result["transport_callbacks"]}
    assert {(x["callback"], x["setter"], x["load_index"], x["call_index"])
            for x in callbacks.values()} == {
      (0x8cfff, 0x8ce88, 600, 601),
      (0x8d120, 0x8ce82, 605, 606),
    }
    inbound = callbacks["inbound_parser"]["context_setup"]
    assert (inbound["address"], inbound["kind"], inbound["memory"],
            inbound["direction"], inbound["index"], inbound["signed_modifier"],
            inbound["ureg_code"]) == (599, "type15a", "DM", "read", 5, 4, 4)
    outbound = callbacks["outbound_service"]["context_setup"]
    assert (outbound["address"], outbound["kind"], outbound["memory"],
            outbound["direction"], outbound["index"], outbound["displacement"],
            outbound["dreg"], outbound["parallel_alu"]) == (
              604, "type4a", "DM", "read", 5, 4, 4,
              {"operation": "PASS", "rn": 12, "rx": 15})
    obj = result["transport_object_constructor"]
    assert [x["address"] for x in obj["instructions"]] == list(range(534, 607))
    assert (obj["argument_swap"]["source_ureg_name"],
            obj["argument_swap"]["destination_ureg_name"],
            obj["argument_swap"]["parallel_alu"]) == (
              "R4", "R8", {"operation": "PASS", "rn": 4, "rx": 8})
    assert obj["constructor_call"]["target"] == 0x8c86b
    assert (obj["returned_pointer_capture"]["source_ureg_name"],
            obj["returned_pointer_capture"]["destination_ureg_name"],
            obj["returned_pointer_capture"]["parallel_alu"]) == (
              "R4", "R15", {"operation": "PASS", "rn": 4, "rx": 8})
    assert (obj["returned_pointer_to_i5"]["source_ureg_name"],
            obj["returned_pointer_to_i5"]["destination_ureg_name"]) == ("R15", "I5")
    store = obj["callback_context_store"]
    assert (store["direction"], store["index"], store["displacement"], store["dreg"]) == (
      "write", 5, 4, 8)
    for key in ("callback_context_load_inbound", "callback_context_load_outbound"):
        load = obj[key]
        assert (load["direction"], load["index"],
                load.get("signed_modifier", load.get("displacement"))) == ("read", 5, 4)


def test_wrong_image_rejected():
    data = bytearray((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
    data[-1] ^= 1
    with pytest.raises(ValueError, match="pinned"):
        analyze(bytes(data))
