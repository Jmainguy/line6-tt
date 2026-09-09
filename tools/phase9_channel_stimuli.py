#!/usr/bin/env python3
"""Create deterministic left-only and right-only copies of a stereo stimulus."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from scipy.io import wavfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    parser.add_argument("antiphase", type=Path, nargs="?")
    args = parser.parse_args()
    outputs = [args.left, args.right]
    if args.antiphase:
        outputs.append(args.antiphase)
    for path in outputs:
        if path.exists():
            parser.error(f"refusing to overwrite {path}")
    rate, samples = wavfile.read(args.source)
    if rate != 48000 or samples.dtype != np.int32 or samples.ndim != 2 or samples.shape[1] != 2:
        parser.error("source must be stereo S32/48-kHz WAV")
    left = samples.copy()
    left[:, 1] = 0
    right = samples.copy()
    right[:, 0] = 0
    wavfile.write(args.left, rate, left)
    wavfile.write(args.right, rate, right)
    labeled = [("left", args.left), ("right", args.right)]
    if args.antiphase:
        antiphase = samples.copy()
        antiphase[:, 1] = -antiphase[:, 0]
        wavfile.write(args.antiphase, rate, antiphase)
        labeled.append(("antiphase", args.antiphase))
    for label, path in labeled:
        print(f"{label}={path} sha256={hashlib.sha256(path.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
