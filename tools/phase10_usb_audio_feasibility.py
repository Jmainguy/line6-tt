"""Compute USB packet/ring constraints from the pinned TT stereo transport.

The calculations never access USB. Physical-photo and pinned-datasheet evidence
independently proves the fitted clock/converters support 96 and 192 kHz; this
module still does not claim the required firmware path is implemented.
"""
import argparse
import json
from pathlib import Path

MICROFRAMES_PER_SECOND = 8000
STOCK_MAX_PACKET = 56
STOCK_CHANNELS = 2
STOCK_SUBSLOT_BYTES = 4
STOCK_RING_WORDS = 168
STOCK_DMA_DESCRIPTORS = 4
IMPLEMENTATION_RATES = (96_000, 192_000)


def packet_bytes(rate, channels, subslot_bytes=STOCK_SUBSLOT_BYTES):
    if rate <= 0 or channels <= 0 or subslot_bytes <= 0:
        raise ValueError("rate, channels and subslot size must be positive")
    # The TT is asynchronous: reserve the next whole frame above the nominal
    # quotient.  This reproduces stock 48 kHz stereo: (48000/8000 + 1)*8=56.
    frames = rate // MICROFRAMES_PER_SECOND + 1
    return frames * channels * subslot_bytes


def analyze():
    cases = []
    for rate in IMPLEMENTATION_RATES:
        required = packet_bytes(rate, STOCK_CHANNELS)
        cases.append({"rate": rate, "channels": STOCK_CHANNELS,
                      "required_max_packet": required,
                      "fits_stock_endpoint": required <= STOCK_MAX_PACKET,
                      "stock_ring_duration_ms": STOCK_RING_WORDS / STOCK_CHANNELS / rate * 1000})
    return {
        "schema": "line6-tt-usb-audio-feasibility-v1",
        "stock": {"rate": 48000, "channels": STOCK_CHANNELS,
                  "subslot_bytes": STOCK_SUBSLOT_BYTES, "significant_bits": 24,
                  "microframes_per_second": MICROFRAMES_PER_SECOND,
                  "endpoint_max_packet": STOCK_MAX_PACKET,
                  "nominal_packet_bytes": 48, "ring_words": STOCK_RING_WORDS,
                  "ring_stereo_frames": 84, "dma_descriptors": STOCK_DMA_DESCRIPTORS},
        "cases": cases,
        "necessary_changes_above_stock_packet": [
            "USB AudioControl/Streaming channel, clock and format descriptors",
            "endpoint wMaxPacketSize and LPC audio context packet limit",
            "four USB DMA descriptors' 56-byte buffer stride and backing storage",
            "40/48/56-byte asynchronous packet-length controller",
            "playback/capture ring capacity and storage",
            "LPC I2S slot/frame configuration and callbacks",
            "SHARC SPORT/PCG/SRU clock and slot routing",
            "CS4272 and CS4392 double/quad-speed control",
        ],
        "hardware_supported_targets": [
            {"rate": 96000, "mclk": 24576000, "mclk_lrck_ratio": 256},
            {"rate": 192000, "mclk": 24576000, "mclk_lrck_ratio": 128},
        ],
        "implementation_order": list(IMPLEMENTATION_RATES),
        "explicitly_out_of_scope_rates": [32_000, 44_100, 64_000, 88_200, 176_400],
        "not_proven": ["converter control-bus ownership and chip selects",
                       "working coherent 96/192-kHz firmware",
                       "more than two LPC-SHARC slots",
                       "independent physical-output buses over USB"],
        "write_authorized": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(analyze(), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(rendered)
        temporary.replace(args.output)
    else:
        print(rendered, end="")
