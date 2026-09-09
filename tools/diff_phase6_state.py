#!/usr/bin/env python3
"""Diff two deterministic Phase-6 state captures without interpreting guesses."""

from __future__ import annotations

import argparse
from pathlib import Path


VOLATILE_FIELDS = {
    ("usb0", "frindex"),
    ("usb0", "usbsts"),
    ("usb0", "endptsetupstat"),
    ("usb0", "endptprime"),
    ("usb0", "endptstat"),
    ("usb0", "endptcomplete"),
}


def parse_capture(path: Path) -> dict[tuple[str, str], str]:
    result: dict[tuple[str, str], str] = {}
    section = "metadata"
    for number, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        # Compare canonical raw fields, not redundant human-readable decoding.
        if line.startswith("channel") and "_decoded=" in line:
            continue
        if not line or line.startswith("Bus ") or line.startswith("data="):
            continue
        if line.startswith("section="):
            section = line.split("=", 1)[1]
            continue
        if "=" not in line:
            continue
        prefix = ""
        for position, token in enumerate(line.split()):
            if "=" not in token:
                continue
            key, value = token.split("=", 1)
            if key in {"format", "label", "started", "finished"}:
                section = "metadata"
            if position == 0 and key.startswith("channel") and "_" in key:
                prefix = key.split("_", 1)[0] + "_"
            elif prefix and not key.startswith("channel"):
                key = prefix + key
            identity = (section, key)
            if identity in result:
                raise ValueError(f"{path}:{number}: duplicate {section}.{key}")
            result[identity] = value
    if result.get(("metadata", "format")) != "line6-tt-phase6-state-v1":
        raise ValueError(f"{path}: unsupported or missing capture format")
    if not result.get(("metadata", "finished")):
        raise ValueError(f"{path}: incomplete capture (no finished marker)")
    return result


def differences(
    before: dict[tuple[str, str], str], after: dict[tuple[str, str], str]
) -> list[tuple[str, str, str, str, bool]]:
    ignored_metadata = {"label", "started", "finished"}
    rows = []
    for section, key in sorted(before.keys() | after.keys()):
        if section == "metadata" and key in ignored_metadata:
            continue
        left = before.get((section, key), "<missing>")
        right = after.get((section, key), "<missing>")
        if left != right:
            rows.append((section, key, left, right, (section, key) in VOLATILE_FIELDS))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    before = parse_capture(args.before)
    after = parse_capture(args.after)
    rows = differences(before, after)
    structural = sum(not volatile for *_, volatile in rows)
    print(f"changed_fields={len(rows)} structural={structural} volatile={len(rows) - structural}")
    for section, key, left, right, volatile in rows:
        kind = "volatile" if volatile else "structural"
        print(f"{kind} {section}.{key}: {left} -> {right}")


if __name__ == "__main__":
    main()
