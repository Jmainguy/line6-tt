#!/usr/bin/env python3
"""Correlate Phase 10 Headphone control with Bluetooth audio at reference interface Input 8."""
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
RECORDER = "phase10_bt_headphone"
SOURCE = "alsa_input.usb-Reference_Audio_Interface.HiFi__Line16__source:capture_MONO"
DESTINATION = f"{RECORDER}:input_MONO"
BT_TARGET = "bluez_output.00_07_80_9E_84_C9.1"

def run(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT).strip()

def wait_port(deadline):
    while time.monotonic() < deadline:
        if DESTINATION in subprocess.check_output(["pw-link", "-i"], text=True).splitlines():
            return
        time.sleep(0.05)
    raise RuntimeError("capture port did not appear")

def rms_db(samples):
    mean = sum(value * value for value in samples) / len(samples)
    return 20 * math.log10(max(math.sqrt(mean) / 2147483648.0, 1e-15))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stimulus", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--client", type=Path, default=Path("target/debug/line6-tt"))
    args = parser.parse_args()
    if args.capture.exists() or args.report.exists():
        parser.error("refusing to overwrite capture or report")
    recorder = subprocess.Popen([
        "pw-record", "--target", "0", "--rate", str(RATE), "--channels", "1",
        "--channel-map", "MONO", "--format", "s32", "--container", "wav",
        "--sample-count", str(12 * RATE), "-P", f"node.name={RECORDER}", str(args.capture),
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    player = None
    events = []
    try:
        wait_port(time.monotonic() + 3)
        run("pw-link", SOURCE, DESTINATION)
        started = time.monotonic()
        player = subprocess.Popen([
            "pw-play", "--target", BT_TARGET, "--rate", str(RATE), "--channels", "2",
            "--channel-map", "FL,FR", "--format", "s32", str(args.stimulus),
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(2)
        events.append({"seconds": time.monotonic()-started, "action": "headphone_false",
                       "output": run(str(args.client), "agent-interface-set-output", "headphone", "false", "--confirm-volatile-write")})
        time.sleep(3)
        events.append({"seconds": time.monotonic()-started, "action": "restore",
                       "output": run(str(args.client), "agent-interface-restore", "--confirm-volatile-write")})
        player_out, player_err = player.communicate(timeout=10)
        recorder_out, recorder_err = recorder.communicate(timeout=10)
    finally:
        for process in (player, recorder):
            if process is not None and process.poll() is None:
                process.terminate(); process.wait(timeout=3)
    if player.returncode != 0 or recorder.returncode not in (0, -15):
        raise RuntimeError(f"playback/capture failure: {player.returncode}/{recorder.returncode} {player_err} {recorder_err}")
    with wave.open(str(args.capture), "rb") as stream:
        if (stream.getframerate(), stream.getnchannels(), stream.getsampwidth()) != (RATE, 1, 4):
            raise RuntimeError("unexpected capture format")
        raw = stream.readframes(stream.getnframes())
    samples = struct.unpack(f"<{len(raw)//4}i", raw)
    levels = {
        "enabled_before_dbfs": rms_db(samples[int(0.5*RATE):int(1.8*RATE)]),
        "disabled_dbfs": rms_db(samples[int(2.5*RATE):int(4.8*RATE)]),
        "restored_dbfs": rms_db(samples[int(5.5*RATE):int(8.0*RATE)]),
    }
    report = {"schema":"line6-tt-phase10-bt-headphone-v1", "rate":RATE,
              "source":SOURCE, "bluetooth_target":BT_TARGET, "events":events, "levels":levels,
              "stimulus_sha256":hashlib.sha256(args.stimulus.read_bytes()).hexdigest(),
              "capture_sha256":hashlib.sha256(args.capture.read_bytes()).hexdigest(),
              "player_stdout":player_out.strip(), "recorder_stdout":recorder_out.strip()}
    report["mute_delta_db"] = levels["disabled_dbfs"] - max(levels["enabled_before_dbfs"], levels["restored_dbfs"])
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    print(json.dumps(report, indent=2, sort_keys=True))

if __name__ == "__main__":
    main()
