#!/usr/bin/env python3
"""Parse AMPLIFi's compact ToneMatch editor symbol table."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import struct
import zlib


HEADER_SIZE = 8
ENTRY_SIZE = 12


@dataclass(frozen=True)
class Symbol:
    symbol_id: int
    name: str
    crc32: int


class SymbolTable:
    def __init__(self, symbols: list[Symbol]) -> None:
        self.symbols = symbols
        self._by_name = {symbol.name: symbol for symbol in symbols}

    @classmethod
    def parse(cls, data: bytes) -> "SymbolTable":
        if len(data) < HEADER_SIZE:
            raise ValueError("symbol table is shorter than its header")
        count, declared_size = struct.unpack_from("<II", data)
        if declared_size != len(data):
            raise ValueError(
                f"declared size {declared_size} does not match file size {len(data)}"
            )
        pool_offset = HEADER_SIZE + count * ENTRY_SIZE
        if pool_offset > len(data):
            raise ValueError("entry table extends beyond the file")
        symbols: list[Symbol] = []
        for symbol_id in range(count):
            offset, stored_crc, byte_length = struct.unpack_from(
                "<III", data, HEADER_SIZE + symbol_id * ENTRY_SIZE
            )
            start = pool_offset + offset
            end = start + byte_length
            if end >= len(data) or data[end] != 0:
                raise ValueError(f"symbol {symbol_id} has invalid string bounds")
            raw_name = data[start:end]
            if zlib.crc32(raw_name) & 0xFFFFFFFF != stored_crc:
                raise ValueError(f"symbol {symbol_id} has invalid CRC32")
            symbols.append(Symbol(symbol_id, raw_name.decode("utf-8"), stored_crc))
        return cls(symbols)

    def by_id(self, symbol_id: int) -> Symbol:
        return self.symbols[symbol_id]

    def by_name(self, name: str) -> Symbol:
        try:
            return self._by_name[name]
        except KeyError as exc:
            raise KeyError(f"unknown symbol: {name}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table", type=Path)
    parser.add_argument("query", nargs="?", help="symbol name or numeric ID")
    args = parser.parse_args()
    table = SymbolTable.parse(args.table.read_bytes())
    if args.query is None:
        for symbol in table.symbols:
            print(f"{symbol.symbol_id:3d} 0x{symbol.crc32:08x} {symbol.name}")
    else:
        try:
            symbol = table.by_id(int(args.query, 0))
        except ValueError:
            symbol = table.by_name(args.query)
        print(f"{symbol.symbol_id} 0x{symbol.crc32:08x} {symbol.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
