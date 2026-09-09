import importlib.util
import math
from pathlib import Path
import struct
import wave


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "run_phase10_amp_main_route_gate", ROOT / "tools/run_phase10_amp_main_route_gate.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_channel_window_mapping_and_levels():
    frames = MODULE.RATE * 2
    left, right = 1 << 29, 1 << 28
    raw = b"".join(struct.pack("<ii", left, right) for _ in range(frames))
    result = MODULE.channel_windows(raw, (("all", 0, 2),))
    assert math.isclose(result["all"]["amp_out_dbfs"], -12.041199826559248)
    assert math.isclose(result["all"]["main_left_dbfs"], -18.06179973983887)


def test_rms_rejects_empty_window():
    try:
        MODULE.rms_db([])
    except ValueError:
        pass
    else:
        raise AssertionError("empty window accepted")


def test_complete_capture_uses_exact_wave_shape(tmp_path):
    capture = tmp_path / "capture.wav"
    with wave.open(str(capture), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(4)
        output.setframerate(MODULE.RATE)
        output.writeframes(b"\0" * MODULE.FRAMES * 8)
    assert MODULE.capture_is_complete(capture)

    with wave.open(str(capture), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(4)
        output.setframerate(MODULE.RATE)
        output.writeframes(b"\0" * (MODULE.FRAMES - 1) * 8)
    assert not MODULE.capture_is_complete(capture)
