#!/usr/bin/env python3
"""Prove the post-rollback boot uses stock SHARC query behavior."""

import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path


READER_SHA256 = "aba344318f7afb1c33e0fe5303fbb3f504641f9439a9bb02c1af2f3c34446c0a"


def run(arguments):
    return subprocess.check_output([str(item) for item in arguments], text=True,
                                   stderr=subprocess.STDOUT).strip()


def fields(output):
    return {name: value for name, value in re.findall(r"([a-z_]+)=([^\s]+)", output)}


def rejected_stock_result(samples):
    """A removed PBEN query may fail explicitly or expire, but must not succeed."""
    terminal = [fields(sample) for sample in samples
                if fields(sample).get("phase") not in (None, "1", "2")]
    if not terminal:
        raise ValueError("reader query did not reach a terminal phase")
    result = terminal[-1]
    if result.get("phase") == "3" and result.get("error") == "0":
        raise ValueError("PBEN-only query still succeeds; stock SHARC is not proven")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--client", type=Path, default=Path("target/release/line6-tt"))
    parser.add_argument("--reader", type=Path, default=Path(
        "evidence/derived/firmware/phase10/pben-query-agent-v1/build1/reader-agent.bin"))
    parser.add_argument("--confirm-post-write-reboot", action="store_true")
    args = parser.parse_args()
    if not args.confirm_post_write_reboot:
        parser.error("requires --confirm-post-write-reboot after a distinct normal reboot")
    if args.output.exists():
        parser.error(f"refusing to overwrite {args.output}")
    if hashlib.sha256(args.reader.read_bytes()).hexdigest() != READER_SHA256:
        parser.error("P8B1 reader hash mismatch")

    before = run([args.client, "agent-info"])
    initial = fields(before)
    if any(initial.get(name) != "0" for name in
           ("state", "error", "generation", "heartbeat", "last_fault")):
        parser.error("loader is not in fresh-boot generation-zero state")
    version = run([args.client, "version"])
    if "version=2.61" not in version:
        parser.error("unexpected LPC firmware version")

    events = [{"action": "preflight", "loader": before, "version": version}]
    active = False
    try:
        events.append({"action": "start", "output": run([
            args.client, "agent-start", args.reader,
            "--confirm-sha256", READER_SHA256])})
        active = True
        info = run([args.client, "agent-reader-info"])
        if "profile=P8B1" not in info:
            raise RuntimeError("unexpected reader profile")
        events.append({"action": "reader_info", "output": info})
        for selector in range(4):
            submitted = run([args.client, "agent-reader-query", str(selector)])
            samples = []
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                sample = run([args.client, "agent-reader-result"])
                samples.append(sample)
                try:
                    result = rejected_stock_result(samples)
                    break
                except ValueError as error:
                    if "did not reach" not in str(error):
                        raise
                time.sleep(0.05)
            else:
                raise RuntimeError(f"selector {selector} did not terminate")
            events.append({"action": "query", "selector": selector,
                           "submitted": submitted, "samples": samples,
                           "terminal": result})
    finally:
        if active:
            events.append({"action": "stop", "output": run([args.client, "agent-stop"])})

    after = run([args.client, "agent-info"])
    final = fields(after)
    if any(final.get(name) != "0" for name in ("state", "error", "last_fault")):
        raise RuntimeError("loader is not clean after reader teardown")
    audio = run([args.client, "audio-info"])
    if "usb_audio=stereo-duplex" not in audio or "rate=48000" not in audio:
        raise RuntimeError("stock USB audio did not enumerate")
    report = {
        "schema": "line6-tt-stock-sharc-postboot-v1",
        "reader_sha256": READER_SHA256,
        "events": events,
        "loader_after": after,
        "audio_after": audio,
        "conclusion": "PBEN-only queries rejected; restored stock SHARC booted",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
