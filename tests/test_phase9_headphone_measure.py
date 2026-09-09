import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
from phase9_audio_measure import RATE, sequence
from phase9_headphone_measure import active_source_channel, analyze


def write(path, values):
    wavfile.write(path, RATE, np.rint(values * np.iinfo(np.int32).max).astype("<i4"))


def test_left_and_right_balanced_polarity(tmp_path):
    stereo = sequence(0.02)
    for active, sign, expected in ((0, 1, "positive"), (1, -1, "negative")):
        source = np.zeros_like(stereo)
        source[:, active] = stereo[:, active]
        capture = np.zeros((source.shape[0] + 300, 2))
        capture[200:200 + source.shape[0], 1] = sign * source[:, active] * 0.5
        stimulus_path = tmp_path / f"stimulus-{active}.wav"
        capture_path = tmp_path / f"capture-{active}.wav"
        write(stimulus_path, source)
        write(capture_path, capture)
        report = analyze(stimulus_path, capture_path, "synthetic")
        assert report["alignment"]["offset_frames"] == 200
        assert report["balanced_input_polarity"] == expected
        assert report["polarity_matches_trs_wiring"]
        assert report["uncontaminated"]
        assert report["measurement"]["response_peak_to_peak_db"] < 1e-5


def test_rejects_nonisolated_source():
    with np.testing.assert_raises(ValueError):
        active_source_channel(sequence())
