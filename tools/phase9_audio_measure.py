#!/usr/bin/env python3
"""Generate and analyze a bounded Phase 9 clean-path measurement sequence."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy import optimize, signal
from scipy.io import wavfile

RATE = 48000
SILENCE_SECONDS = 1
SWEEP_SECONDS = 4
TONE_SECONDS = 4
AMPLITUDE = 0.1


def sequence(amplitude=AMPLITUDE):
    silence = np.zeros(RATE * SILENCE_SECONDS)
    t_sweep = np.arange(RATE * SWEEP_SECONDS) / RATE
    sweep = amplitude * signal.chirp(t_sweep, 20, SWEEP_SECONDS, 20000, method="logarithmic")
    fade = signal.windows.tukey(sweep.size, 0.02)
    sweep *= fade
    t_tone = np.arange(RATE * TONE_SECONDS) / RATE
    tone = amplitude * np.sin(2 * np.pi * 997 * t_tone) * signal.windows.tukey(t_tone.size, 0.02)
    mono = np.concatenate((silence, sweep, tone))
    return np.column_stack((mono, mono))


def write_stimulus(path, amplitude=AMPLITUDE):
    samples = np.rint(sequence(amplitude) * np.iinfo(np.int32).max).astype("<i4")
    wavfile.write(path, RATE, samples)
    return samples


def read_capture(path):
    if path.suffix.lower() == ".wav":
        rate, samples = wavfile.read(path)
        if rate != RATE:
            raise ValueError(f"capture rate {rate}, expected {RATE}")
    else:
        raw = path.read_bytes()
        if len(raw) % 8:
            raise ValueError("capture is not complete stereo S32_LE frames")
        samples = np.frombuffer(raw, dtype="<i4").reshape((-1, 2))
    if samples.ndim != 2 or samples.shape[1] != 2:
        raise ValueError("capture must be stereo")
    return samples.astype(np.float64) / np.iinfo(np.int32).max


def rms(values):
    return float(np.sqrt(np.mean(np.square(values))))


def db(value):
    return float(20 * np.log10(max(value, 1e-15)))


def align_capture(capture, source):
    if capture.shape[0] < source.shape[0]:
        raise ValueError("capture is shorter than the reference stimulus")
    reference = np.mean(source, axis=1)
    best = None
    for channel in range(capture.shape[1]):
        correlation = signal.correlate(capture[:, channel], reference, mode="valid", method="fft")
        index = int(np.argmax(np.abs(correlation)))
        score = float(abs(correlation[index]))
        if best is None or score > best[0]:
            best = (score, index, channel)
    _, offset, channel = best
    aligned = capture[offset : offset + source.shape[0]]
    return aligned, {"offset_frames": offset, "offset_ms": offset * 1000 / RATE,
                     "correlation_channel": channel}


def chirp_transfer(sweep_out, sweep_in):
    """Estimate transfer magnitude only where the logarithmic chirp excites each bin."""
    frequencies, _, source_stft = signal.stft(
        sweep_in, fs=RATE, window="hann", nperseg=4096, noverlap=3072,
        boundary=None, padded=False)
    _, _, output_stft = signal.stft(
        sweep_out, fs=RATE, window="hann", nperseg=4096, noverlap=3072,
        boundary=None, padded=False)
    points = np.geomspace(30, 18000, 121)
    response = []
    for frequency in points:
        index = int(np.argmin(np.abs(frequencies - frequency)))
        source_power = np.square(np.abs(source_stft[index]))
        excited = source_power > np.max(source_power) * 0.05
        transfer = np.sum(output_stft[index, excited] *
                          np.conj(source_stft[index, excited])) / np.sum(source_power[excited])
        response.append(db(abs(transfer)))
    return points, np.asarray(response)


def fit_tone(values):
    times = np.arange(values.size) / RATE
    frequencies, power = signal.periodogram(values, RATE, nfft=2 ** 20)
    search = (frequencies >= 990) & (frequencies <= 1004)
    coarse = float(frequencies[search][np.argmax(power[search])])

    def solve(frequency):
        basis = np.column_stack((np.sin(2 * np.pi * frequency * times),
                                 np.cos(2 * np.pi * frequency * times),
                                 np.ones(values.size)))
        coefficients, _, _, _ = np.linalg.lstsq(basis, values, rcond=None)
        residual = values - basis @ coefficients
        return float(np.mean(np.square(residual))), coefficients

    # The full-window residual has many narrow local minima. Refine only around
    # the independently located periodogram peak rather than treating 990--1004
    # Hz as a globally unimodal optimization interval.
    fitted = optimize.minimize_scalar(
        lambda frequency: solve(frequency)[0],
        bounds=(coarse - 0.1, coarse + 0.1), method="bounded",
        options={"xatol": 1e-10})
    candidates = [(float(fitted.x), *solve(float(fitted.x))),
                  (997.0, *solve(997.0))]
    received_frequency, error_power, coefficients = min(candidates, key=lambda item: item[1])
    fundamental_rms = float(np.hypot(coefficients[0], coefficients[1]) / np.sqrt(2))
    return received_frequency, db(np.sqrt(error_power) / max(fundamental_rms, 1e-30))


def analyze_channel(values, source_values):
    required = RATE * (SILENCE_SECONDS + SWEEP_SECONDS + TONE_SECONDS)
    if values.size < required:
        raise ValueError(f"capture has {values.size} frames, requires at least {required}")
    values = values[:required]
    silence = values[: RATE * SILENCE_SECONDS]
    sweep_out = values[RATE * SILENCE_SECONDS : RATE * (SILENCE_SECONDS + SWEEP_SECONDS)]
    tone_out = values[-RATE * TONE_SECONDS :]
    sweep_in = source_values[RATE * SILENCE_SECONDS : RATE * (SILENCE_SECONDS + SWEEP_SECONDS)]
    bins, response = chirp_transfer(sweep_out, sweep_in)
    reference = float(np.median(response[(bins >= 100) & (bins <= 5000)]))
    relative = response - reference
    # Exclude the deterministic Tukey fades, fit the exact fundamental and DC,
    # then treat only the remaining RMS as distortion plus noise.
    trim = RATE // 10
    fitted = tone_out[trim:-trim]
    received_frequency, thdn_db = fit_tone(fitted)
    return {
        "peak_dbfs": db(float(np.max(np.abs(values)))),
        "silence_rms_dbfs": db(rms(silence)),
        "tone_rms_dbfs": db(rms(tone_out)),
        "received_tone_hz": received_frequency,
        "received_tone_offset_ppm": (received_frequency / 997 - 1) * 1e6,
        "thd_plus_n_db": thdn_db,
        "response_reference_db": reference,
        "response_min_relative_db": float(np.min(relative)),
        "response_max_relative_db": float(np.max(relative)),
        "response_peak_to_peak_db": float(np.ptp(relative)),
        "response_points": [{"hz": float(f), "relative_db": float(v)} for f, v in zip(bins, relative)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", type=Path)
    parser.add_argument("--amplitude", type=float, default=AMPLITUDE,
                        help="generated peak amplitude; safety-limited to 0 < amplitude <= 0.25")
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--stimulus", type=Path,
                        help="reference WAV; defaults to the generated measurement sequence")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--session-report", type=Path,
                        help="synchronized TT capture JSON to cross-check")
    parser.add_argument("--topology",
                        help="exact physical cable/pad/input/output description")
    args = parser.parse_args()
    if not 0 < args.amplitude <= 0.25:
        parser.error("--amplitude must be greater than zero and no more than 0.25")
    if args.generate:
        samples = write_stimulus(args.generate, args.amplitude)
        print(f"stimulus={args.generate} frames={len(samples)} sha256={hashlib.sha256(args.generate.read_bytes()).hexdigest()}")
    if args.capture:
        if not args.report:
            parser.error("--capture requires --report")
        capture = read_capture(args.capture)
        source = read_capture(args.stimulus) if args.stimulus else \
            np.rint(sequence() * np.iinfo(np.int32).max) / np.iinfo(np.int32).max
        stimulus_hash = hashlib.sha256(args.stimulus.read_bytes()).hexdigest() \
            if args.stimulus else hashlib.sha256(
                np.rint(sequence() * np.iinfo(np.int32).max).astype("<i4").tobytes()).hexdigest()
        if source.shape[0] != RATE * (SILENCE_SECONDS + SWEEP_SECONDS + TONE_SECONDS):
            raise ValueError("reference stimulus has the wrong frame count")
        capture, alignment = align_capture(capture, source)
        session = None
        if args.session_report:
            session_data = json.loads(args.session_report.read_text())
            capture_hash = hashlib.sha256(args.capture.read_bytes()).hexdigest()
            if session_data.get("capture_sha256") != capture_hash:
                raise ValueError("session report capture SHA-256 does not match")
            playback = session_data.get("playback")
            if not playback or playback.get("stimulus_sha256") != stimulus_hash:
                raise ValueError("session report playback stimulus SHA-256 does not match")
            phase_times = {event["phase"]: event["seconds"]
                           for event in session_data.get("events", [])}
            start = playback.get("started_seconds")
            duration = playback.get("audio", {}).get("frames", 0) / RATE
            if 4 not in phase_times or 5 not in phase_times or start is None or \
               start < phase_times[4] or start + duration > phase_times[5]:
                raise ValueError("stimulus was not wholly contained in CLEAN_ACTIVE")
            session = {
                "path": str(args.session_report),
                "sha256": hashlib.sha256(args.session_report.read_bytes()).hexdigest(),
                "clean_active_start_seconds": phase_times[4],
                "clean_active_end_seconds": phase_times[5],
                "stimulus_start_seconds": start,
                "stimulus_end_seconds": start + duration,
                "timing_verified": True,
            }
        report = {
            "schema": "line6-tt-phase9-audio-measurement-v1",
            "sample_rate": RATE,
            "capture_sha256": hashlib.sha256(args.capture.read_bytes()).hexdigest(),
            "stimulus_sha256": stimulus_hash,
            "stimulus": str(args.stimulus) if args.stimulus else "generated-default",
            "topology": args.topology,
            "session": session,
            "frames": int(capture.shape[0]),
            "alignment": alignment,
            "channels": [analyze_channel(capture[:, channel], source[:, channel]) for channel in range(2)],
            "clean_path_proven": False,
            "note": "Set clean_path_proven only after calibrated routing, alignment, gain, and acceptance thresholds are documented.",
        }
        args.report.write_text(json.dumps(report, indent=2) + "\n")
        print(f"report={args.report}")
    if not args.generate and not args.capture:
        parser.error("select --generate and/or --capture")


if __name__ == "__main__":
    main()
