"""Extract the exact 2.61 image-5 symbols; never substitute the app table."""
import hashlib
import json
from pathlib import Path
import struct
from amplifi_symbols import SymbolTable

IMAGE_SHA = "55ff5e7d61b51cc4583e3b847e24626e80d80ddd1fa5c9372593381ab80f9e2e"


def extract(image):
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA:
        raise ValueError("expected pinned 2.61 image 5")
    offset = struct.unpack_from("<I", image, 12)[0]
    size = struct.unpack_from("<I", image, 20)[0]
    raw = image[offset:offset + size]
    table = SymbolTable.parse(raw)
    return raw, table


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    raw, table = extract((root / "evidence/derived/l6ia/image-05-decoded.bin").read_bytes())
    out = root / "evidence/derived/firmware/phase6"
    (out / "firmware-261-symbols.bin").write_bytes(raw)
    report = dict(image5_sha256=IMAGE_SHA, symbols_sha256=hashlib.sha256(raw).hexdigest(),
                  symbols=[dict(id=s.symbol_id, name=s.name, crc32=s.crc32) for s in table.symbols])
    (out / "firmware-261-symbols.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"extracted {len(table.symbols)} symbols; sha256={report['symbols_sha256']}")
