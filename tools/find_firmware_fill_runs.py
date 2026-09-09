#!/usr/bin/env python3
"""List long 0x00/0xff runs inside an AMPLIFi code image's loaded regions.

Fill runs are only space candidates. They are not safe code caves until static
references, loader behavior, runtime writes, DMA, stacks, heaps, and integrity
requirements have been ruled out separately.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import struct

from amplifi_firmware import validate_image
from amplifi_loader_elements import parse_primary_elements


@dataclass(frozen=True)
class FillRun:
    region: str
    byte: int
    file_start: int
    file_end: int
    runtime_start: int

    @property
    def size(self) -> int:
        return self.file_end - self.file_start


def find_runs(decoded: bytes, minimum: int = 32) -> list[FillRun]:
    if minimum <= 0:
        raise ValueError('minimum must be positive')
    validate_image(decoded)
    primary_end = struct.unpack_from("<I", decoded, 4)[0]
    secondary_base = struct.unpack_from("<I", decoded, 0x2C)[0]
    regions = [
        (f"primary_{index}", element.data_offset, element.data_end, element.destination)
        for index, element in enumerate(parse_primary_elements(decoded))
    ]
    regions.append(("secondary", primary_end, len(decoded), secondary_base))
    result: list[FillRun] = []
    for name, file_start, file_end, runtime_base in regions:
        cursor = file_start
        while cursor < file_end:
            fill = decoded[cursor]
            if fill not in (0x00, 0xFF):
                cursor += 1
                continue
            end = cursor + 1
            while end < file_end and decoded[end] == fill:
                end += 1
            if end - cursor >= minimum:
                result.append(
                    FillRun(
                        name,
                        fill,
                        cursor,
                        end,
                        runtime_base + cursor - file_start,
                    )
                )
            cursor = end
    return sorted(result, key=lambda run: (-run.size, run.runtime_start))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decoded", type=Path)
    parser.add_argument("--minimum", type=int, default=32)
    args = parser.parse_args()
    if args.minimum <= 0:
        parser.error("--minimum must be positive")
    for run in find_runs(args.decoded.read_bytes(), args.minimum):
        print(
            f"region={run.region} fill=0x{run.byte:02x} size=0x{run.size:x} "
            f"file=0x{run.file_start:x}..0x{run.file_end:x} "
            f"runtime=0x{run.runtime_start:x}..0x{run.runtime_start + run.size:x}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
