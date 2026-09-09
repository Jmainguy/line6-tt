#!/usr/bin/env python3
"""Validate booted loader v2 and acquire a read-only v16 preset-bank backup."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


LOADER_V2_ENVELOPE_SHA256 = "63aec092ce0623d9ee505122513a7c8545a15719674ca2057ab71c7e060edb50"
LIBRARIAN_V16_SHA256 = "85dc53c39cb60b31572e48b5c361d96b535f1dda7726937fd4d16a70ce7e40ee"
SYMBOL_OBJECT_SHA256 = "ccaaac522ed7d94f0091a778fbc8fbb7b08c314b36eb128181f7f25f02249442"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command: list[str], transcript: list[dict[str, object]]) -> str:
    result = subprocess.run(command, text=True, capture_output=True, check=False)
    transcript.append(
        {
            "command": command,
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    )
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(command)}\n{result.stderr}")
    return result.stdout


def require(text: str, fragments: tuple[str, ...], operation: str) -> None:
    missing = [fragment for fragment in fragments if fragment not in text]
    if missing:
        raise RuntimeError(f"{operation} missing required fields: {missing}; output={text!r}")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--confirm-loader-v2-envelope-sha256",
        required=True,
        choices=[LOADER_V2_ENVELOPE_SHA256],
    )
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("output directory already exists")

    cli = root / "target/release/line6-tt"
    agent = root / "evidence/derived/firmware/phase10/librarian-agent-v16/build1/librarian.bin"
    active = root / "evidence/derived/firmware/phase10/live-20260907/34-loader-v2-postcommit-backup.bin"
    symbol_map = root / "evidence/derived/firmware/phase6/saved-preset-symbol-map.json"
    catalog = root / "evidence/derived/firmware/phase6/firmware-261-symbols.bin"
    for path in (cli, agent, active, symbol_map, catalog):
        if not path.is_file():
            raise SystemExit(f"required artifact missing: {path}")
    if digest(active) != LOADER_V2_ENVELOPE_SHA256:
        raise SystemExit("committed loader-v2 envelope hash mismatch")
    if digest(agent) != LIBRARIAN_V16_SHA256:
        raise SystemExit("librarian-v16 hash mismatch")
    mapping = json.loads(symbol_map.read_text())
    if mapping.get("object_sha256") != SYMBOL_OBJECT_SHA256:
        raise SystemExit("saved symbol-map object hash mismatch")

    args.output.mkdir()
    transcript: list[dict[str, object]] = []
    transcript_path = args.output / "transcript.json"
    started = False
    try:
        info = run([str(cli), "agent-info"], transcript)
        require(
            info,
            ("agent_abi=1", "features=0x00000001", "state=0", "error=0", "last_fault=0"),
            "loader-v2 cold-boot identity",
        )
        version = run([str(cli), "version"], transcript)
        require(version, ("version=2.61", "raw=0x02610000"), "firmware identity")
        run(
            [
                str(cli),
                "agent-start",
                str(agent),
                "--confirm-sha256",
                LIBRARIAN_V16_SHA256,
            ],
            transcript,
        )
        started = True
        active_info = run([str(cli), "agent-info"], transcript)
        require(
            active_info,
            ("features=0x00000001", "state=3", "error=0", "last_fault=0"),
            "active v16 identity",
        )
        capability = run([str(cli), "librarian-agent-info", "0"], transcript)
        require(capability, ("usb_accessed=true", "index=0", "file_size="), "preset-zero metadata")
        bank = args.output / "bank"
        backup = run([str(cli), "librarian-agent-backup", str(bank)], transcript)
        require(backup, ("raw_bank_verified=true", "preset_count=100"), "raw bank backup")
        verified = run([str(cli), "librarian-verify-raw-bank", str(bank)], transcript)
        require(verified, ("raw_bank_valid=true", "preset_count=100"), "independent bank verification")
        for index in range(100):
            preset = bank / f"preset-{index:03}.bin"
            run(
                [
                    str(cli),
                    "librarian-decode-raw",
                    str(preset),
                    "--symbol-map",
                    str(symbol_map),
                    "--firmware-catalog",
                    str(catalog),
                    "--validate-structure",
                    "--output",
                    str(args.output / f"preset-{index:03}.json"),
                ],
                transcript,
            )
        stopped = run([str(cli), "librarian-agent-retire"], transcript)
        require(
            stopped,
            ("librarian_worker_retired=true", "agent_stopped=true", "last_fault=0"),
            "v16 retire and stop",
        )
        started = False
        final_info = run([str(cli), "agent-info"], transcript)
        require(
            final_info,
            ("features=0x00000001", "state=0", "error=0", "last_fault=0"),
            "loader-v2 post-stop state",
        )
    finally:
        if started:
            try:
                run([str(cli), "librarian-agent-retire"], transcript)
            except Exception:
                pass
        transcript_path.write_text(json.dumps(transcript, indent=2) + "\n")

    summary = {
        "loader_v2_envelope_sha256": LOADER_V2_ENVELOPE_SHA256,
        "librarian_v16_sha256": LIBRARIAN_V16_SHA256,
        "preset_count": 100,
        "symbol_map_object_sha256": SYMBOL_OBJECT_SHA256,
        "all_structures_validated": True,
        "replay_authorized": False,
        "agent_stopped": True,
    }
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
