#!/usr/bin/env python3
"""Capture reference interface stimulus, TT USB input, and one TT analog output synchronously."""
import argparse
import hashlib
import json
import subprocess
import time
import wave
from pathlib import Path

from run_phase9_capture import (parse_status, run, valid_playback_volume,
                                valid_pw_play_exit, valid_pw_record_exit)

RATE = 48000
FRAMES = RATE * 12
CHANNEL_MAP = "FL,FR,RL,RR"
RECORDER = "phase9_roundtrip"
DEFAULT_PLAYBACK = "alsa_output.usb-Reference_Audio_Interface.HiFi__Line3__sink"
FIXED_LINKS = (
    ("alsa_output.usb-Reference_Audio_Interface.HiFi__Line3__sink:monitor_MONO", f"{RECORDER}:input_FL"),
    ("alsa_input.usb-Line_6_AMPLIFi_TT_0-02.analog-stereo:capture_FL", f"{RECORDER}:input_FR"),
    ("alsa_input.usb-Line_6_AMPLIFi_TT_0-02.analog-stereo:capture_FR", f"{RECORDER}:input_RL"),
    ("alsa_input.usb-Reference_Audio_Interface.HiFi__Line16__source:capture_MONO", f"{RECORDER}:input_RR"),
)


def wait_for_ports(deadline):
    required = {destination for _, destination in FIXED_LINKS}
    while time.monotonic() < deadline:
        ports = set(subprocess.check_output(["pw-link", "-i"], text=True).splitlines())
        if required <= ports:
            return
        time.sleep(0.05)
    raise RuntimeError("four-channel recorder ports did not appear")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stimulus", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--client", type=Path, default=Path("target/release/line6-tt"))
    parser.add_argument("--agent", type=Path, required=True)
    parser.add_argument("--confirm-sha256", required=True)
    parser.add_argument("--playback-target", default=DEFAULT_PLAYBACK)
    parser.add_argument("--playback-volume", type=float, default=1.0)
    parser.add_argument("--latency-frames", type=int, default=128)
    parser.add_argument("--physical-output", required=True)
    parser.add_argument("--topology", required=True)
    args = parser.parse_args()
    for path in (args.capture, args.report):
        if path.exists():
            parser.error(f"refusing to overwrite {path}")
    actual_agent = hashlib.sha256(args.agent.read_bytes()).hexdigest()
    if actual_agent != args.confirm_sha256.lower():
        parser.error("agent SHA-256 does not match confirmation")
    if not valid_playback_volume(args.playback_volume):
        parser.error("playback volume is outside the reviewed 0 < gain <= 1.0 range")
    if args.latency_frames < 64 or args.latency_frames > 1024 or \
       args.latency_frames & (args.latency_frames - 1):
        parser.error("latency frames must be a power of two from 64 through 1024")
    with wave.open(str(args.stimulus), "rb") as stream:
        stimulus_audio = {"rate": stream.getframerate(), "channels": stream.getnchannels(),
                          "sample_width": stream.getsampwidth(), "frames": stream.getnframes()}
    if stimulus_audio != {"rate": RATE, "channels": 2, "sample_width": 4,
                          "frames": RATE * 9}:
        parser.error(f"stimulus must be exactly nine seconds stereo S32/48-kHz: {stimulus_audio}")

    capture = subprocess.Popen([
        "pw-record", "--target", "0", "--rate", str(RATE), "--channels", "4",
        "--channel-map", CHANNEL_MAP, "--format", "s32", "--container", "wav",
        "--latency", str(args.latency_frames),
        "--sample-count", str(FRAMES), "-P", f"node.name={RECORDER}", str(args.capture),
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    playback = None
    started = time.monotonic()
    events = []
    try:
        wait_for_ports(started + 3)
        for source, destination in FIXED_LINKS:
            subprocess.check_output(["pw-link", source, destination], text=True,
                                    stderr=subprocess.STDOUT)
        arm_output = run([str(args.client), "agent-clean-arm"])
        queue_output = run([str(args.client), "agent-clean-queue"])
        last_phase = None
        final = None
        playback_error = ""
        deadline = started + 17
        while time.monotonic() < deadline:
            status = parse_status(run([str(args.client), "agent-clean-status"]))
            now = time.monotonic() - started
            if status["phase"] != last_phase:
                events.append({"seconds": now, "phase": status["phase"]})
                last_phase = status["phase"]
            if status["phase"] == 4 and playback is None:
                playback_started = now
                playback = subprocess.Popen([
                    "pw-play", "--target", args.playback_target, "--rate", str(RATE),
                    "--channels", "2", "--channel-map", "FL,FR", "--format", "s32",
                    "--latency", str(args.latency_frames),
                    "--volume", str(args.playback_volume), str(args.stimulus),
                ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                _, playback_error = playback.communicate(timeout=12)
            if status["phase"] in (6, 7):
                final = status
                break
            time.sleep(0.01)
        if final is None or final["phase"] != 6 or final["disabled_mask"] != 0x3ff or \
           final["restored_mask"] != 0x3ff or final["first_error"] != 0 or \
           final["final_model"] != final["original_model"]:
            raise RuntimeError(f"clean worker failed closed: {final}")
        _, capture_error = capture.communicate(timeout=15)
    finally:
        for process in (playback, capture):
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait(timeout=3)

    with wave.open(str(args.capture), "rb") as stream:
        audio = {"rate": stream.getframerate(), "channels": stream.getnchannels(),
                 "sample_width": stream.getsampwidth(), "frames": stream.getnframes()}
    if audio != {"rate": RATE, "channels": 4, "sample_width": 4, "frames": FRAMES}:
        raise RuntimeError(f"unexpected capture format: {audio}")
    if playback is None or not valid_pw_play_exit(playback.returncode, playback_error, args.stimulus):
        raise RuntimeError("stimulus playback did not complete")
    if not valid_pw_record_exit(capture.returncode, capture_error, args.capture):
        raise RuntimeError(f"capture failed ({capture.returncode}): {capture_error.strip()}")
    result = {
        "schema": "line6-tt-phase9-roundtrip-v1",
        "agent_sha256": actual_agent,
        "stimulus_sha256": hashlib.sha256(args.stimulus.read_bytes()).hexdigest(),
        "capture_sha256": hashlib.sha256(args.capture.read_bytes()).hexdigest(),
        "audio": audio,
        "channel_map": {"FL": "reference interface Output 4 digital monitor",
                        "FR": "TT USB capture left", "RL": "TT USB capture right",
                        "RR": f"{args.physical_output} captured by reference interface Input 8"},
        "links": [{"source": source, "destination": destination}
                  for source, destination in FIXED_LINKS],
        "physical_output": args.physical_output,
        "topology": args.topology,
        "playback_target": args.playback_target,
        "playback_volume": args.playback_volume,
        "requested_latency_frames": args.latency_frames,
        "playback_started_seconds": playback_started,
        "events": events,
        "final_status": final,
        "agent_arm": arm_output.strip(),
        "agent_queue": queue_output.strip(),
        "pw_record_returncode": capture.returncode,
        "pw_record_stderr": capture_error.strip(),
    }
    args.report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"capture={args.capture} sha256={result['capture_sha256']}")
    print(f"report={args.report} terminal_phase={final['phase']}")


if __name__ == "__main__":
    main()
