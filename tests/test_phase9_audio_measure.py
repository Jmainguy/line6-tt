import json
from pathlib import Path
import subprocess
import wave

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/phase9_audio_measure.py"
PYTHON = "/usr/bin/python3"


def test_stimulus_and_identity_capture_report(tmp_path):
    stimulus = tmp_path / "stimulus.wav"
    report = tmp_path / "report.json"
    subprocess.run([PYTHON, str(TOOL), "--generate", str(stimulus)], check=True)
    with wave.open(str(stimulus), "rb") as stream:
        assert stream.getframerate() == 48000
        assert stream.getnframes() == 432000
        assert stream.getnchannels() == 2
        assert stream.getsampwidth() == 4
    subprocess.run([PYTHON, str(TOOL), "--capture", str(stimulus), "--report", str(report)], check=True)
    data = json.loads(report.read_text())
    assert data["schema"] == "line6-tt-phase9-audio-measurement-v1"
    assert data["frames"] == 432000 and not data["clean_path_proven"]
    for channel in data["channels"]:
        assert channel["response_peak_to_peak_db"] < 0.05
        assert channel["peak_dbfs"] < -19.9
        assert channel["thd_plus_n_db"] < -150
    assert data["alignment"]["offset_frames"]==0


def test_finds_pipewire_lead_in_before_analysis(tmp_path):
    stimulus=tmp_path/"stimulus.wav";capture=tmp_path/"capture.wav";report=tmp_path/"report.json"
    subprocess.run([PYTHON,str(TOOL),"--generate",str(stimulus)],check=True)
    with wave.open(str(stimulus),"rb") as source:
        params=source.getparams();samples=source.readframes(source.getnframes())
    with wave.open(str(capture),"wb") as target:
        target.setparams(params);target.writeframes(b"\0"*(1234*2*4)+samples)
    subprocess.run([PYTHON,str(TOOL),"--capture",str(capture),"--stimulus",str(stimulus),"--report",str(report)],check=True)
    data=json.loads(report.read_text())
    assert data["alignment"]["offset_frames"]==1234
    assert data["alignment"]["offset_ms"]==1234*1000/48000


def test_rejects_truncated_raw_capture(tmp_path):
    capture = tmp_path / "bad.s32le"
    capture.write_bytes(b"123")
    result = subprocess.run([PYTHON, str(TOOL), "--capture", str(capture),
        "--report", str(tmp_path / "report.json")], capture_output=True)
    assert result.returncode != 0
