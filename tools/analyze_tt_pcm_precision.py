"""Offline S32_LE stereo precision/peak evidence; no device or playback access."""
import argparse
import array
import hashlib
import json
import math
from pathlib import Path
import struct
import sys


def analyze(raw):
    if len(raw) % 8 or not raw:
        raise ValueError('expected nonempty complete stereo S32_LE frames')
    samples = array.array('i')
    if samples.itemsize != 4: raise ValueError('requires 32-bit array ints')
    samples.frombytes(raw)
    if sys.byteorder != 'little': samples.byteswap()
    channels = []
    for channel in range(2):
        values = samples[channel::2]
        hi, lo = max(values), min(values)
        channels.append(dict(
            min=lo, max=hi, count_at_min=values.count(lo), count_at_max=values.count(hi),
            normalized_rms=math.sqrt(sum(v*v for v in values)/len(values))/(2**31),
            near_full_scale_samples=sum(abs(v) > 0.99 * 2**31 for v in values),
            nonzero_low_byte_samples=sum(bool(v & 255) for v in values),
            not_exactly_representable_as_float32=sum(
                struct.unpack('<f', struct.pack('<f', v))[0] != v for v in values)))
    return dict(format='tt-pcm-precision-v1', frames=len(raw)//8,
                raw_sha256=hashlib.sha256(raw).hexdigest(), channels=channels,
                scope='Numerical observations only; no proof of DSP origin, clean signal, or clipping stage.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = analyze(args.raw.read_bytes())
    with args.output.open('x') as output:
        json.dump(report, output, indent=2)
        output.write('\n')
