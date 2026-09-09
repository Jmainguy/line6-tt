import importlib.util
from pathlib import Path
import pytest

TOOL=Path(__file__).resolve().parents[1]/"tools/run_phase9_capture.py"
spec=importlib.util.spec_from_file_location("run_phase9_capture",TOOL)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


def test_parse_complete_status():
    text="""phase=0x00000006
original_model=0x0000004d
applied_model=0x00000042
final_model=0x0000004d
disabled_mask=0x000003ff
restored_mask=0x000003ff
first_error=0x00000000
"""
    status=module.parse_status(text)
    assert status["phase"]==6 and status["disabled_mask"]==0x3ff


def test_parse_status_rejects_incomplete_record():
    with pytest.raises(ValueError,match="missing clean status fields"):
        module.parse_status("phase=0x00000006\n")


def test_pw_record_exit_accepts_only_reproduced_sample_count_quirk(tmp_path):
    output=tmp_path/"capture.wav"
    assert module.valid_pw_record_exit(0,"",output)
    assert module.valid_pw_record_exit(1,str(output)+"\n",output)
    assert not module.valid_pw_record_exit(1,"different.wav\n",output)
    assert not module.valid_pw_record_exit(-15,str(output)+"\n",output)


def test_pw_play_exit_accepts_only_reproduced_sample_count_quirk(tmp_path):
    stimulus=tmp_path/"stimulus.wav"
    assert module.valid_pw_play_exit(0,"",stimulus)
    assert module.valid_pw_play_exit(1,str(stimulus)+"\n",stimulus)
    assert not module.valid_pw_play_exit(1,"unrelated error",stimulus)


def test_initial_playback_volume_is_hard_limited():
    assert module.valid_playback_volume(1.0)
    assert module.valid_playback_volume(0.001)
    assert not module.valid_playback_volume(0)
    assert not module.valid_playback_volume(1.000001)
