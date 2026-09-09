"""Decode the pinned constant Precision Clock Generator A configuration."""
import hashlib
from pathlib import Path

from sharc_spdif_references import _decoded
from sharc_transport_markers import IMAGE_SHA256

SEQUENCE = (
    (0x8CF1C, 0x8CF1D, 0x24C1, "PCG_CTLA1", 0xC0400008),
    (0x8CF1E, 0x8CF1F, 0x24C4, "PCG_PW1",   0x01000100),
    (0x8CF20, 0x8CF21, 0x24C0, "PCG_CTLA0", 0xC0000200),
)


def analyze(data):
    if hashlib.sha256(data).hexdigest() != IMAGE_SHA256:
        raise ValueError("expected pinned image 4")
    decoded = {item["address"]: item for item in _decoded(data)}
    writes = []
    for load_at, write_at, register, name, value in SEQUENCE:
        load = decoded[load_at]
        write = decoded[write_at]
        if not (load.get("kind") == "type17a" and load.get("ureg_name") == "I4"
                and load.get("immediate") == value):
            raise ValueError(f"PCG constant load changed at {load_at:#x}")
        if not (write.get("kind") == "type10a_direct_move" and
                write.get("memory") == "DM" and write.get("direction") == "write" and
                write.get("ureg_name") == "I4" and write.get("direct_address") == register):
            raise ValueError(f"PCG write changed at {write_at:#x}")
        writes.append({"load_at": load_at, "write_at": write_at,
          "register": name, "value": value})
    ctla1, pw1, ctla0 = (item[4] for item in SEQUENCE)
    clock_divider = ctla1 & 0xFFFFF
    frame_sync_divider = ctla0 & 0xFFFFF
    phase = (((ctla0 >> 20) & 0x3FF) << 10) | ((ctla1 >> 20) & 0x3FF)
    return {
      "image_sha256": IMAGE_SHA256,
      "writes": writes,
      "clock_divider": clock_divider,
      "frame_sync_divider": frame_sync_divider,
      "serial_bits_per_frame": frame_sync_divider // clock_divider,
      "frame_sync_phase_input_clocks": phase,
      "half_serial_clock_input_clocks": clock_divider // 2,
      "pcga_pulse_width": pw1 & 0xFFFF,
      "clock_and_frame_sync_enable_bits": (ctla0 >> 30) & 0x3,
      "clock_source_selector": "PCG_EXTA_I" if ctla1 & (1 << 31) else "CLKIN",
      "frame_sync_source_selector": "PCG_EXTA_I" if ctla1 & (1 << 30) else "CLKIN",
      "caveats": [
        "the constant code path is not proof of current PCGA register state",
        "PCG_SYNC1 can override the selected source with PCLK; its active state is unresolved",
        "the packed program routes DAI_PB14_O to PCG_EXTA_I, but its frequency remains unresolved",
        "a 64-bit serial frame does not identify the physical converter or connector",
      ],
    }


if __name__ == "__main__":
    import json
    root = Path(__file__).resolve().parents[1]
    print(json.dumps(analyze((root / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes()), indent=2))
