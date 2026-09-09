#!/usr/bin/env python3
"""Synchronize a bounded TT clean-state worker with a PipeWire capture."""
import argparse
import hashlib
import json
import re
import subprocess
import time
import wave
from pathlib import Path

RATE = 48000
CHANNELS = 2
DEFAULT_FRAMES = RATE * 12
DEFAULT_TARGET = "alsa_input.usb-Line_6_AMPLIFi_TT_0-02.analog-stereo"
FINAL_PHASES = {6, 7}


def parse_status(text):
    fields = {name: int(value, 16) for name, value in
              re.findall(r"^([a-z_]+)=0x([0-9a-fA-F]{8})$", text, re.MULTILINE)}
    required = {"phase", "original_model", "applied_model", "final_model",
                "disabled_mask", "restored_mask", "first_error"}
    missing = sorted(required - fields.keys())
    if missing:
        raise ValueError(f"missing clean status fields: {', '.join(missing)}")
    return fields


def run(command):
    return subprocess.check_output(command, text=True, stderr=subprocess.STDOUT)


def valid_pw_record_exit(returncode, stderr, output):
    return returncode == 0 or (returncode == 1 and stderr.strip() == str(output))


def valid_pw_play_exit(returncode, stderr, stimulus):
    return returncode == 0 or (returncode == 1 and stderr.strip() == str(stimulus))


def valid_playback_volume(volume):
    return 0 < volume <= 1.0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--client", type=Path, default=Path("target/release/line6-tt"))
    parser.add_argument("--agent", type=Path, required=True)
    parser.add_argument("--confirm-sha256", required=True)
    parser.add_argument("--reuse-active", action="store_true",
                        help="reuse the already loaded persistent worker")
    parser.add_argument("--target", default=DEFAULT_TARGET)
    parser.add_argument("--frames", type=int, default=DEFAULT_FRAMES)
    parser.add_argument("--stimulus-description", required=True)
    parser.add_argument("--play-stimulus", type=Path,
                        help="WAV to start only after CLEAN_ACTIVE is observed")
    parser.add_argument("--playback-target",
                        help="exact PipeWire sink for --play-stimulus")
    parser.add_argument("--playback-volume", type=float, default=0.1,
                        help="PipeWire stimulus gain; safety-limited to 0 < gain <= 1.0")
    args = parser.parse_args()
    if args.frames < RATE * 2 or args.frames > RATE * 60:
        parser.error("--frames must cover 2..60 seconds at 48 kHz")
    for path in (args.output, args.report):
        if path.exists():
            parser.error(f"refusing to overwrite {path}")
    expected = args.confirm_sha256.lower()
    actual = hashlib.sha256(args.agent.read_bytes()).hexdigest()
    if actual != expected:
        parser.error(f"agent SHA-256 {actual} does not match confirmation {expected}")
    if bool(args.play_stimulus) != bool(args.playback_target):
        parser.error("--play-stimulus and --playback-target are required together")
    if not valid_playback_volume(args.playback_volume):
        parser.error("--playback-volume must be greater than zero and no more than 1.0")
    stimulus_audio = None
    if args.play_stimulus:
        with wave.open(str(args.play_stimulus), "rb") as stream:
            stimulus_audio = {"rate": stream.getframerate(),
                              "channels": stream.getnchannels(),
                              "sample_width": stream.getsampwidth(),
                              "frames": stream.getnframes()}
        if stimulus_audio["rate"] != RATE or stimulus_audio["channels"] != CHANNELS or \
           stimulus_audio["sample_width"] != 4:
            parser.error(f"stimulus must be stereo S32/48-kHz WAV: {stimulus_audio}")
        if stimulus_audio["frames"] > RATE * 9:
            parser.error("stimulus must be at most 9 seconds inside the 10-second clean window")

    capture = subprocess.Popen([
        "pw-record", "--target", args.target, "--rate", str(RATE),
        "--channels", str(CHANNELS), "--channel-map", "FL,FR",
        "--format", "s32", "--container", "wav", "--sample-count",
        str(args.frames), str(args.output),
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    started = time.monotonic()
    events = []
    playback = None
    playback_started = None
    playback_error = ""
    try:
        time.sleep(0.5)
        if capture.poll() is not None:
            _, error = capture.communicate()
            raise RuntimeError(f"pw-record exited before the clean session: {error.strip()}")
        start_output = "reused active agent" if args.reuse_active else run([
            str(args.client), "agent-start", str(args.agent),
            "--confirm-sha256", expected])
        arm_output = run([str(args.client), "agent-clean-arm"])
        queue_output = run([str(args.client), "agent-clean-queue"])
        last_phase = None
        final = None
        deadline = started + args.frames / RATE + 5
        while time.monotonic() < deadline:
            status_text = run([str(args.client), "agent-clean-status"])
            status = parse_status(status_text)
            now = time.monotonic() - started
            if status["phase"] != last_phase:
                events.append({"seconds": now, "phase": status["phase"]})
                last_phase = status["phase"]
            if status["phase"] == 4 and args.play_stimulus and playback is None:
                playback_started = now
                playback = subprocess.Popen([
                    "pw-play", "--target", args.playback_target,
                    "--rate", str(RATE), "--channels", str(CHANNELS),
                    "--channel-map", "FL,FR", "--format", "s32",
                    "--volume", str(args.playback_volume),
                    str(args.play_stimulus),
                ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                # Do not issue EP0 status reads while isochronous audio carries
                # the measurement signal. They share the TT USB device and can
                # disturb sample timing. The nine-second stimulus is bounded to
                # finish before the measured ten-second clean hold expires.
                _, playback_error = playback.communicate(timeout=12)
            if status["phase"] in FINAL_PHASES:
                final = status
                break
            time.sleep(0.01)
        if final is None:
            raise RuntimeError("clean worker did not reach a rollback terminal phase")
        if final["phase"] != 6 or final["disabled_mask"] != 0x3ff or \
           final["restored_mask"] != 0x3ff or final["first_error"] != 0 or \
           final["final_model"] != final["original_model"]:
            raise RuntimeError(f"clean worker failed closed: {final}")
        _, capture_error = capture.communicate(timeout=args.frames / RATE + 5)
        if playback is not None and playback.stdout is not None:
            _, playback_error = playback.communicate(timeout=15)
    finally:
        if playback is not None and playback.poll() is None:
            playback.terminate()
            playback.wait(timeout=3)
        if capture.poll() is None:
            capture.terminate()
            capture.wait(timeout=3)

    with wave.open(str(args.output), "rb") as stream:
        audio = {"rate": stream.getframerate(), "channels": stream.getnchannels(),
                 "sample_width": stream.getsampwidth(), "frames": stream.getnframes()}
    if audio != {"rate": RATE, "channels": CHANNELS, "sample_width": 4,
                 "frames": args.frames}:
        raise RuntimeError(f"unexpected capture format: {audio}")
    # PipeWire 1.6.8 returns 1 after a successful --sample-count capture and
    # prints exactly the destination path. Accept only that reproduced form,
    # and only after the complete WAV geometry above has passed.
    if not valid_pw_record_exit(capture.returncode, capture_error, args.output):
        raise RuntimeError(f"pw-record failed ({capture.returncode}): {capture_error.strip()}")
    if playback is not None and not valid_pw_play_exit(
            playback.returncode, playback_error, args.play_stimulus):
        raise RuntimeError(f"pw-play failed ({playback.returncode}): {playback_error.strip()}")
    result = {
        "schema": "line6-tt-phase9-synchronized-capture-v1",
        "agent_sha256": actual,
        "capture_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
        "target": args.target,
        "stimulus_description": args.stimulus_description,
        "audio": audio,
        "pw_record_returncode": capture.returncode,
        "pw_record_stderr": capture_error.strip(),
        "playback": None if playback is None else {
            "target": args.playback_target,
            "volume": args.playback_volume,
            "stimulus": str(args.play_stimulus),
            "stimulus_sha256": hashlib.sha256(args.play_stimulus.read_bytes()).hexdigest(),
            "audio": stimulus_audio,
            "started_seconds": playback_started,
            "returncode": playback.returncode,
            "stderr": playback_error.strip(),
        },
        "events": events,
        "final_status": final,
        "agent_start": start_output.strip(),
        "agent_arm": arm_output.strip(),
        "agent_queue": queue_output.strip(),
        "clean_path_proven": False,
        "note": "Control timing is synchronized; calibrated stimulus/alignment and acceptance thresholds remain required.",
    }
    args.report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"capture={args.output} sha256={result['capture_sha256']}")
    print(f"report={args.report} terminal_phase={final['phase']}")


if __name__ == "__main__":
    main()
