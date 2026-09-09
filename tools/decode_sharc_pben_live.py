#!/usr/bin/env python3
"""Decode the four live ADSP-21489 SRU_PBEN words into physical DAI outputs."""

import argparse
import json


def decode(words):
    if len(words) != 4:
        raise ValueError("exactly four PBEN words are required")
    outputs = []
    fields = []
    for register, word in enumerate(words):
        if word & ~0x3FFFFFFF:
            raise ValueError(f"PBEN{register} has reserved high bits set")
        for field in range(5):
            selector = (word >> (field * 6)) & 0x3F
            pin = register * 5 + field + 1
            fields.append({"pin": pin, "selector": selector, "enabled": selector == 1})
            if selector == 1:
                outputs.append(pin)
            elif selector != 0:
                raise ValueError(f"PBEN{register} pin {pin} has unsupported selector {selector}")
    return {"words": [f"0x{word:08x}" for word in words], "output_pins": outputs, "fields": fields}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("words", nargs=4, type=lambda value: int(value, 0))
    args = parser.parse_args()
    print(json.dumps(decode(args.words), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
