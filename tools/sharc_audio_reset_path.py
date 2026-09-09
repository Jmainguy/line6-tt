"""Pin the startup control transfers that force SRU/PCG audio clocks off."""
import hashlib
from pathlib import Path

from sharc_spdif_references import _decoded
from sharc_transport_markers import IMAGE_SHA256

SRU_LOW_TARGET = 0x8CCDF
PCG_ZERO_TARGET = 0x8CF09
CALLS = ((0x8E649, SRU_LOW_TARGET), (0x8E64C, PCG_ZERO_TARGET))
PCG_ZERO_REGISTERS = {
  0x8CF09: "PCG_CTLA0", 0x8CF0A: "PCG_CTLB0", 0x8CF0B: "PCG_CTLC0",
  0x8CF0C: "PCG_CTLA1", 0x8CF0D: "PCG_CTLB1", 0x8CF0E: "PCG_CTLC1",
  0x8CF0F: "PCG_PW1", 0x8CF10: "PCG_PW2", 0x8CF11: "PCG_SYNC1",
  0x8CF12: "PCG_SYNC2",
}


def analyze(data):
    if hashlib.sha256(data).hexdigest() != IMAGE_SHA256:
        raise ValueError("expected pinned image 4")
    decoded = list(_decoded(data))
    by_address = {item["address"]: item for item in decoded}
    transfers = []
    for at, target in CALLS:
        insn = by_address[at]
        if not (insn.get("kind") == "type25a_cjump" and insn.get("target") == target
                and insn.get("delayed") is True):
            raise ValueError(f"startup audio reset transfer changed at {at:#x}")
        transfers.append(insn)

    # M5 is established as the zero modifier by both startup register-init
    # paths. No decoded immediate/register-transfer assignment changes M5
    # between the later initializer and the PCG reset routine.
    m5_assignments = []
    for item in decoded:
        if item["address"] > 0x8CF12:
            break
        if item.get("kind") == "type17a" and item.get("ureg_name") == "M5":
            m5_assignments.append(item)
        elif item.get("kind") == "type5a_register_transfer" and item.get("destination_ureg") == 37:
            m5_assignments.append(item)
    if [(x["address"], x.get("immediate")) for x in m5_assignments] != [
      (0x8C6CD, 0), (0x8C6FE, 0)]:
        raise ValueError("M5 zero provenance changed")

    zero_writes = []
    for at, name in PCG_ZERO_REGISTERS.items():
        insn = by_address[at]
        if not (insn.get("kind") == "type10a_direct_move" and
                insn.get("direction") == "write" and insn.get("memory") == "DM" and
                insn.get("ureg_name") == "M5"):
            raise ValueError(f"PCG zero write changed at {at:#x}")
        zero_writes.append({"instruction": insn, "register": name, "value": 0})
    return {
      "image_sha256": IMAGE_SHA256,
      "startup_control_transfers": transfers,
      "m5_zero_assignments": m5_assignments,
      "pcg_zero_writes": zero_writes,
      "sru_low_target": SRU_LOW_TARGET,
      "pcg_zero_target": PCG_ZERO_TARGET,
      "caveats": [
        "static reachability does not replace a live register observation",
        "the containing startup routine's top-level invocation is not proven here",
        "later indirect code paths can reconfigure SRU and PCG state",
      ],
    }


if __name__ == "__main__":
    import json
    root = Path(__file__).resolve().parents[1]
    print(json.dumps(analyze((root / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes()), indent=2))
