#!/usr/bin/env python3
"""Fail-closed verification for a phase-10 agent-loader-v2 candidate."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

from amplifi_firmware import validate_image
from amplifi_loader_elements import parse_primary_elements
from build_phase10_agent_loader_candidate import BASE, STOCK_TMF, package
from package_ahb_bridge_probe import NEAR, package_archive


EXPECTED_FORMAT = "line6-tt-agent-loader-v2"
HOOK_ADDRESS = 0x1000B97C
CODE_LIMIT = 0x10018000
STATE_ADDRESS = 0x200020A4


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    root = args.candidate.resolve()

    manifest = json.loads((root / "manifest.json").read_text())
    rollback = (root / "rollback-image-00.bin").read_bytes()
    image = (root / "image-00-decoded.bin").read_bytes()
    tmf = (root / "candidate.tmf").read_bytes()
    builds = []
    for number in (1, 2):
        directory = root / f"build{number}"
        builds.append(tuple((directory / name).read_bytes() for name in (
            "hook.bin", "payload.bin", "state.bin"
        )))

    require(manifest["format"] == EXPECTED_FORMAT, "unexpected candidate format")
    require(manifest["installed"] is False, "manifest must not claim installation")
    require(manifest["live_validated"] is False, "manifest must not claim live validation")
    require(rollback == BASE.read_bytes(), "rollback is not the pinned baseline")
    require(manifest["base_sha256"] == sha256(rollback), "rollback hash mismatch")
    require(builds[0] == builds[1], "independent loader builds differ")

    hook, code, state = builds[0]
    require(len(hook) == 4, "dispatcher hook must be exactly four bytes")
    require(0 < len(code) <= CODE_LIMIT - NEAR, "loader exceeds the near-code cave")
    require(len(state) == manifest["state_bytes"], "state size mismatch")
    require(manifest["hook_bytes"] == len(hook), "hook size mismatch")
    require(manifest["permanent_code_bytes"] == len(code), "code size mismatch")
    require(manifest["near_headroom"] == CODE_LIMIT - NEAR - len(code), "headroom mismatch")
    require(manifest["loader_features"] == {"command_out": True, "max_payload": 64},
            "unexpected loader feature set")

    regenerated = package(rollback, hook, code, state)
    require(image == regenerated, "decoded image is not an exact deterministic regeneration")
    validate_image(image)
    require(manifest["image_sha256"] == sha256(image), "decoded-image hash mismatch")

    regenerated_tmf = package_archive(STOCK_TMF.read_bytes(), image)
    require(tmf == regenerated_tmf, "TMF is not an exact protected-record round trip")
    require(manifest["tmf_sha256"] == sha256(tmf), "TMF hash mismatch")

    before = parse_primary_elements(rollback)
    after = parse_primary_elements(image)
    require(before[:2] == after[:2], "protected first two load-element geometries changed")
    require(after[2].destination == before[2].destination, "third-element destination changed")
    require(after[2].length - before[2].length == len(state) + 4,
            "third-element growth is not the expected alignment byte/state/padding extent")
    require(STATE_ADDRESS + len(state) <= 0x20002400,
            "loader state overlaps the volatile agent window")

    report = {
        "verified": True,
        "candidate": str(root),
        "rollback_sha256": sha256(rollback),
        "image_sha256": sha256(image),
        "tmf_sha256": sha256(tmf),
        "authorized_runtime_writes": {
            "dispatcher_hook": [f"0x{HOOK_ADDRESS:08x}", f"0x{HOOK_ADDRESS + len(hook):08x}"],
            "near_code_and_zero_fill": [f"0x{NEAR:08x}", f"0x{CODE_LIMIT:08x}"],
            "loader_state": [f"0x{STATE_ADDRESS:08x}", f"0x{STATE_ADDRESS + len(state):08x}"],
        },
        "volatile_agent_window": ["0x20002400", "0x20004000"],
        "exact_image_regeneration": True,
        "exact_tmf_regeneration": True,
        "independent_builds_equal": True,
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, ValueError, json.JSONDecodeError) as error:
        print(f"verification failed: {error}", file=sys.stderr)
        raise SystemExit(1)
