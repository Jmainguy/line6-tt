#!/usr/bin/env python3
"""Capture a bounded reference interface analog loopback reference for Phase 9."""
import argparse
import hashlib
import json
import subprocess
import time
import wave
from pathlib import Path

from run_phase9_capture import valid_playback_volume, valid_pw_play_exit, valid_pw_record_exit

RATE = 48000
CHANNELS = 2
FRAMES = RATE * 12
DEFAULT_OUTPUT = "alsa_output.usb-Reference_Audio_Interface.HiFi__Line2__sink"
DEFAULT_INPUT = "alsa_input.usb-Reference_Audio_Interface.HiFi__Line16__source"


def wav_geometry(path):
    with wave.open(str(path), "rb") as stream:
        return {"rate": stream.getframerate(), "channels": stream.getnchannels(),
                "sample_width": stream.getsampwidth(), "frames": stream.getnframes()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stimulus", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--output-target", default=DEFAULT_OUTPUT)
    parser.add_argument("--input-target", default=DEFAULT_INPUT)
    parser.add_argument("--playback-volume", type=float, default=0.1)
    parser.add_argument("--topology", required=True)
    args = parser.parse_args()
    for path in (args.capture, args.report):
        if path.exists():
            parser.error(f"refusing to overwrite {path}")
    if not valid_playback_volume(args.playback_volume):
        parser.error("--playback-volume must be greater than zero and no more than 1.0")
    stimulus_audio = wav_geometry(args.stimulus)
    if stimulus_audio["rate"] != RATE or stimulus_audio["channels"] != CHANNELS or \
       stimulus_audio["sample_width"] != 4 or stimulus_audio["frames"] > RATE * 9:
        parser.error(f"stimulus must be at most nine seconds of stereo S32/48-kHz WAV: {stimulus_audio}")

    capture = subprocess.Popen([
        "pw-record", "--target", args.input_target, "--rate", str(RATE),
        "--channels", str(CHANNELS), "--channel-map", "FL,FR", "--format", "s32",
        "--container", "wav", "--sample-count", str(FRAMES), str(args.capture),
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    playback = None
    started = time.monotonic()
    try:
        time.sleep(0.5)
        if capture.poll() is not None:
            _, error = capture.communicate()
            raise RuntimeError(f"pw-record exited before playback: {error.strip()}")
        playback_started = time.monotonic() - started
        playback = subprocess.Popen([
            "pw-play", "--target", args.output_target, "--rate", str(RATE),
            "--channels", str(CHANNELS), "--channel-map", "FL,FR", "--format", "s32",
            "--volume", str(args.playback_volume), str(args.stimulus),
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        _, playback_error = playback.communicate(timeout=15)
        _, capture_error = capture.communicate(timeout=15)
    finally:
        for process in (playback, capture):
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait(timeout=3)

    audio = wav_geometry(args.capture)
    if audio != {"rate": RATE, "channels": CHANNELS, "sample_width": 4, "frames": FRAMES}:
        raise RuntimeError(f"unexpected capture format: {audio}")
    if not valid_pw_play_exit(playback.returncode, playback_error, args.stimulus):
        raise RuntimeError(f"pw-play failed ({playback.returncode}): {playback_error.strip()}")
    if not valid_pw_record_exit(capture.returncode, capture_error, args.capture):
        raise RuntimeError(f"pw-record failed ({capture.returncode}): {capture_error.strip()}")
    result = {
        "schema": "line6-tt-phase9-reference-interface-reference-v1",
        "topology": args.topology,
        "stimulus": str(args.stimulus),
        "stimulus_sha256": hashlib.sha256(args.stimulus.read_bytes()).hexdigest(),
        "stimulus_audio": stimulus_audio,
        "capture": str(args.capture),
        "capture_sha256": hashlib.sha256(args.capture.read_bytes()).hexdigest(),
        "capture_audio": audio,
        "input_target": args.input_target,
        "output_target": args.output_target,
        "playback_volume": args.playback_volume,
        "playback_started_seconds": playback_started,
        "playback_returncode": playback.returncode,
        "playback_stderr": playback_error.strip(),
        "pw_record_returncode": capture.returncode,
        "pw_record_stderr": capture_error.strip(),
        "calibrated_voltage": False,
        "note": "Digital gain is bounded; voltage remains uncalibrated until measured or derived from a verified Roland gain setting.",
    }
    args.report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"capture={args.capture} sha256={result['capture_sha256']}")
    print(f"report={args.report}")


if __name__ == "__main__":
    main()
