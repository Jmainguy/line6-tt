#!/usr/bin/env python3
"""Measure the stock Ampout=true/false route at Amp Out and Main Left together."""

import argparse
import hashlib
import json
import math
import struct
import subprocess
import time
import wave
from pathlib import Path

RATE = 48000
FRAMES = RATE * 11
AGENT_SHA256 = "1969bb44289511fa369ad82f2b4eccf4a9f7ac9073dd8b10fb0e9af504bb4a6e"
RECORDER = "phase10_amp_main_route"
AMP_SOURCE = "alsa_input.usb-Reference_Audio_Interface.HiFi__Line15__source:capture_MONO"
MAIN_SOURCE = "alsa_input.usb-Reference_Audio_Interface.HiFi__Line16__source:capture_MONO"
PLAYBACK = "alsa_output.usb-Reference_Audio_Interface.HiFi__Line3__sink"


def run(args):
    return subprocess.check_output([str(item) for item in args], text=True,
                                   stderr=subprocess.STDOUT).strip()


def rms_db(samples):
    if not samples:
        raise ValueError("empty level window")
    mean = sum(value * value for value in samples) / len(samples)
    return 20 * math.log10(max(math.sqrt(mean) / 2147483648.0, 1e-15))


def channel_windows(raw, windows):
    samples = struct.unpack(f"<{len(raw) // 4}i", raw)
    left, right = samples[0::2], samples[1::2]
    result = {}
    for name, begin, end in windows:
        first, last = int(begin * RATE), int(end * RATE)
        result[name] = {"amp_out_dbfs": rms_db(left[first:last]),
                        "main_left_dbfs": rms_db(right[first:last])}
    return result


def wait_ports(deadline):
    destinations = {f"{RECORDER}:input_FL", f"{RECORDER}:input_FR"}
    while time.monotonic() < deadline:
        if destinations <= set(subprocess.check_output(["pw-link", "-i"], text=True).splitlines()):
            return
        time.sleep(0.05)
    raise RuntimeError("route-gate recorder ports did not appear")


def capture_is_complete(path):
    """PipeWire may return 1 after satisfying --sample-count; trust exact WAV shape."""
    try:
        with wave.open(str(path), "rb") as source:
            return (source.getframerate(), source.getnchannels(), source.getsampwidth(),
                    source.getnframes()) == (RATE, 2, 4, FRAMES)
    except (FileNotFoundError, EOFError, wave.Error):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stimulus", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--client", type=Path, default=Path("target/release/line6-tt"))
    parser.add_argument("--agent", type=Path,
                        default=Path("evidence/derived/firmware/phase10/interface-agent-v13/interface.bin"))
    parser.add_argument("--confirm-cables", action="store_true")
    args = parser.parse_args()
    if not args.confirm_cables:
        parser.error("requires --confirm-cables after Amp Out->Input7 and Main Left->Input8")
    for path in (args.capture, args.report):
        if path.exists():
            parser.error(f"refusing to overwrite {path}")
    if hashlib.sha256(args.agent.read_bytes()).hexdigest() != AGENT_SHA256:
        parser.error("interface agent hash mismatch")
    with wave.open(str(args.stimulus), "rb") as source:
        if (source.getframerate(), source.getnchannels(), source.getsampwidth(),
                source.getnframes()) != (RATE, 2, 4, RATE * 9):
            parser.error("stimulus must be exact nine-second stereo S32/48-kHz")

    events = []
    recorder = player = None
    active = prepared = restored = False
    try:
        events.append({"action": "agent_start", "output": run([
            args.client, "agent-start", args.agent, "--confirm-sha256", AGENT_SHA256])})
        active = True
        events.append({"action": "prepare", "output": run([
            args.client, "agent-interface-prepare"])})
        prepared = True
        recorder = subprocess.Popen([
            "pw-record", "--target", "0", "--rate", str(RATE), "--channels", "2",
            "--channel-map", "FL,FR", "--format", "s32", "--container", "wav",
            "--sample-count", str(FRAMES), "-P", f"node.name={RECORDER}", str(args.capture),
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        wait_ports(time.monotonic() + 3)
        run(["pw-link", AMP_SOURCE, f"{RECORDER}:input_FL"])
        run(["pw-link", MAIN_SOURCE, f"{RECORDER}:input_FR"])
        started = time.monotonic()
        player = subprocess.Popen([
            "pw-play", "--target", PLAYBACK, "--rate", str(RATE), "--channels", "2",
            "--channel-map", "FL,FR", "--format", "s32", str(args.stimulus),
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(2.5)
        events.append({"seconds": time.monotonic() - started, "action": "ampout_false",
                       "output": run([args.client, "agent-interface-override-jack-state",
                                      "amp-out", "false", "--confirm-volatile-write"])})
        time.sleep(3.0)
        events.append({"seconds": time.monotonic() - started, "action": "restore",
                       "output": run([args.client, "agent-interface-restore",
                                      "--confirm-volatile-write"])})
        restored = True
        player_out, player_err = player.communicate(timeout=8)
        recorder_out, recorder_err = recorder.communicate(timeout=8)
        if player.returncode != 0 or (recorder.returncode != 0 and
                                      not capture_is_complete(args.capture)):
            raise RuntimeError(f"audio process failed: {player.returncode}/{recorder.returncode} "
                               f"{player_err} {recorder_err}")
    finally:
        for process in (player, recorder):
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait(timeout=3)
        if prepared:
            if not restored:
                run([args.client, "agent-interface-restore", "--confirm-volatile-write"])
            run([args.client, "agent-interface-retire"])
            run([args.client, "agent-stop"])
        elif active:
            run([args.client, "agent-stop"])

    with wave.open(str(args.capture), "rb") as source:
        if (source.getframerate(), source.getnchannels(), source.getsampwidth()) != (RATE, 2, 4):
            raise RuntimeError("unexpected route-gate capture format")
        raw = source.readframes(source.getnframes())
    levels = channel_windows(raw, (("physical_true", 0.75, 2.25),
                                   ("usb_false", 3.0, 5.0),
                                   ("restored_true", 6.0, 8.0)))
    report = {
        "schema": "line6-tt-phase10-amp-main-route-v1", "rate": RATE,
        "agent_sha256": AGENT_SHA256, "stimulus_sha256": hashlib.sha256(args.stimulus.read_bytes()).hexdigest(),
        "capture_sha256": hashlib.sha256(args.capture.read_bytes()).hexdigest(),
        "channels": {"FL": "TT Amp Out -> reference interface Input 7", "FR": "TT Main Left -> reference interface Input 8"},
        "stimulus_route": "reference interface Output 4 -> TT Guitar In", "events": events, "levels": levels,
        "player_stdout": player_out.strip(), "recorder_stdout": recorder_out.strip(),
    }
    report["amp_restore_delta_db"] = levels["restored_true"]["amp_out_dbfs"] - levels["physical_true"]["amp_out_dbfs"]
    report["main_false_minus_true_db"] = levels["usb_false"]["main_left_dbfs"] - max(
        levels["physical_true"]["main_left_dbfs"], levels["restored_true"]["main_left_dbfs"])
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
