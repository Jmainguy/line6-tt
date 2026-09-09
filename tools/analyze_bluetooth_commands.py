"""Resolve command strings from the pinned stock loader elements; no USB access."""
import hashlib
import json
from pathlib import Path
import struct

from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA

LITERALS = (0x10010324, 0x1001048C, 0x100104EC, 0x1001064C,
            0x10010650, 0x100106E0, 0x10010784, 0x10010840, 0x100108B0)


def analyze(image):
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError("expected pinned stock image 0")
    elements = parse_primary_elements(image)

    def location(address, length=1):
        for element in elements:
            if element.destination <= address and address + length <= element.runtime_end:
                return element.file_offset_for_runtime(address), element.data_end
        raise ValueError("address outside primary load elements")

    commands = []
    for literal in LITERALS:
        offset, _ = location(literal, 4)
        address = struct.unpack_from("<I", image, offset)[0]
        offset, end = location(address)
        value = image[offset:min(end, offset + 160)]
        if b"\0" not in value:
            raise ValueError("unterminated command string")
        command = value.split(b"\0", 1)[0].decode("ascii")
        commands.append(dict(literal=f"0x{literal:08x}", address=f"0x{address:08x}",
                             file_offset=offset, command=command))
    events = []
    for index in range(16):
        offset, _ = location(0x1001097C + 4 * index, 4)
        address = struct.unpack_from("<I", image, offset)[0]
        offset, end = location(address)
        value = image[offset:min(end, offset + 160)]
        if b"\0" not in value:
            raise ValueError("unterminated event prefix")
        events.append(dict(index=index, address=f"0x{address:08x}",
                           prefix=value.split(b"\0", 1)[0].decode("ascii")))
    return dict(source_sha256=STOCK_SHA, commands=commands, event_prefixes=events,
                scope="Static command vocabulary, not live module identity or profile support.")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    result = analyze((root / "evidence/derived/l6ia/image-00-decoded.bin").read_bytes())
    output = root / "evidence/derived/firmware/phase6/bluetooth-command-literals.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
