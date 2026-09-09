import subprocess
import sys
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from proxy_message import decode_property_read, decode_scalar_property_write


def test_actual_c_encoder_matches_existing_read_decoder(tmp_path):
    binary = tmp_path / 'encode'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=undefined', '-fsanitize-undefined-trap-on-error',
                    '-I', str(ROOT / 'firmware'),
                    str(ROOT / 'tests/property_read_frame_test.c'), '-o', str(binary)],
                   check=True)
    frame = subprocess.check_output([str(binary)], timeout=5)
    result = decode_property_read(frame)
    assert result.request_word == 0x80000001
    assert result.object_handle == 0x1234
    assert result.property_id == 0x251
    with pytest.raises(ValueError):
        decode_scalar_property_write(frame)
