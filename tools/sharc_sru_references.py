"""Pin bounded, constant SHARC SRU route assignments in image 4.

This deliberately reports only read/modify/write sequences whose field mask
and replacement value are statically recoverable.  It is not a live-state
decoder and does not infer board connector names from DAI pin numbers.
"""
import hashlib
from pathlib import Path

from sharc_spdif_references import _decoded
from sharc_transport_markers import IMAGE_SHA256

REGISTER_NAMES = {
    0x2430: "SRU_CLK0", 0x2431: "SRU_CLK1",
    0x2450: "SRU_FS0", 0x2451: "SRU_FS1",
    0x2460: "SRU_PIN0", 0x2463: "SRU_PIN3", 0x2464: "SRU_PIN4",
}

CLOCK_SOURCES = {0x1C: "PCG_CLKA_O", 0x1D: "PCG_CLKB_O", 0x1E: "LOW", 0x1F: "HIGH"}
FS_SOURCES = {0x1C: "PCG_FSA_O", 0x1D: "PCG_FSB_O", 0x1E: "LOW", 0x1F: "HIGH"}
PIN_SOURCES = {
    0x0D: "DAI_PB14_O", 0x38: "PCG_CLKA_O", 0x3A: "PCG_FSA_O",
    0x45: "DIT_O", 0x7E: "LOW", 0x7F: "HIGH",
}

# (mode, read address, write address, register, field, width, selector,
#  mask-load address or None, value-load address)
SPECS = [
    ("enable", 0x8CC81, 0x8CC86, 0x2460, "DAI_PB01_I", 7, 0x0D, 0x8CC82, 0x8CC84),
    ("enable", 0x8CC87, 0x8CC8B, 0x2463, "DAI_PB13_I", 7, 0x38, 0x8CC82, 0x8CC89),
    ("enable", 0x8CC8C, 0x8CC91, 0x2464, "DAI_PB19_I", 7, 0x3A, 0x8CC8D, 0x8CC8F),
    ("disable", 0x8CCE6, 0x8CCEB, 0x2460, "DAI_PB01_I", 7, 0x7E, 0x8CCE7, 0x8CCE8),
    ("disable", 0x8CCEC, 0x8CCEF, 0x2463, "DAI_PB13_I", 7, 0x7E, 0x8CCE7, 0x8CCE8),
    ("disable", 0x8CCF0, 0x8CCF5, 0x2464, "DAI_PB19_I", 7, 0x7E, 0x8CCF1, 0x8CCF3),
]

for mode, base, selector in (("enable", 0x8CC92, 0x1C), ("disable", 0x8CCF6, 0x1E)):
    # SPORT0..4 fields occupy five successive 5-bit fields in SRU_FS0.
    writes = (base + 5, base + 11, base + 17, base + 23, base + 29)
    reads = (base, base + 6, base + 12, base + 18, base + 24)
    masks = (base + 1, base + 7, base + 13, base + 19, base + 25)
    values = (base + 2, base + 8, base + 14, base + 20, base + 26)
    for sport in range(5):
        SPECS.append((mode, reads[sport], writes[sport], 0x2450,
          f"SPORT{sport}_FS_I", 5, selector, masks[sport], values[sport]))

for mode, base, selector in (("enable", 0x8CCB0, 0x1C), ("disable", 0x8CD14, 0x1E)):
    # The immediate registers prepared by the preceding FS sequence are reused.
    reads = (base, base + 4, base + 8, base + 12, base + 16)
    writes = (base + 3, base + 7, base + 11, base + 15, base + 19)
    for sport in range(5):
        SPECS.append((mode, reads[sport], writes[sport], 0x2430,
          f"SPORT{sport}_CLK_I", 5, selector, None, None))


def _validate_move(insn, address, direction, register):
    if not (insn.get("kind") == "type10a_direct_move" and
            insn.get("address") == address and insn.get("memory") == "DM" and
            insn.get("direction") == direction and
            insn.get("direct_address") == register and insn.get("ureg_name") == "R2"):
        raise ValueError(f"SRU {direction} changed at {address:#x}")


def analyze(data):
    if hashlib.sha256(data).hexdigest() != IMAGE_SHA256:
        raise ValueError("expected pinned image 4")
    decoded = list(_decoded(data))
    by_address = {item["address"]: item for item in decoded}
    direct = [item for item in decoded if item.get("kind") == "type10a_direct_move"
              and 0x2430 <= item.get("direct_address", -1) <= 0x247B]
    dit_o_field_literals = {0x45 << shift for shift in (0, 7, 14, 21)}
    dit_o_literal_loads = [item for item in decoded if item.get("kind") == "type17a"
      and item.get("immediate") in dit_o_field_literals]
    routes = []
    for mode, read_at, write_at, register, field, width, selector, mask_at, value_at in SPECS:
        _validate_move(by_address[read_at], read_at, "read", register)
        _validate_move(by_address[write_at], write_at, "write", register)
        if mask_at is not None and by_address[mask_at].get("kind") != "type17a":
            raise ValueError(f"SRU mask load changed at {mask_at:#x}")
        if value_at is not None and by_address[value_at].get("kind") != "type17a":
            raise ValueError(f"SRU value load changed at {value_at:#x}")
        sources = PIN_SOURCES if register >= 0x2460 else FS_SOURCES if register >= 0x2450 else CLOCK_SOURCES
        routes.append({"mode": mode, "read_at": read_at, "write_at": write_at,
          "register": REGISTER_NAMES[register], "field": field, "width": width,
          "selector": selector, "source": sources[selector]})
    return {
      "image_sha256": IMAGE_SHA256,
      "bounded_direct_access_count": len(direct),
      "constant_routes": routes,
      "dit_o_literal_loads": dit_o_literal_loads,
      "literal_dit_o_pin_assignment_found": bool(dit_o_literal_loads),
      "caveats": [
        "constant routes describe code paths, not current register state",
        "DAI pin numbers are not yet correlated to TT connector nets",
        "no constant DIT_O-to-pin assignment was proven; it may be table-driven",
      ],
    }


if __name__ == "__main__":
    import json
    root = Path(__file__).resolve().parents[1]
    print(json.dumps(analyze((root / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes()), indent=2))
