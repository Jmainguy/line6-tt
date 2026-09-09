import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def test_rust_execute_to_c_submission(tmp_path):
    producer,consumer=tmp_path/'producer',tmp_path/'consumer'
    subprocess.run(['rustc','--edition=2024',str(ROOT/'tests/read_execute_wire_fixture.rs'),
                    '-o',str(producer)],check=True)
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror',
                    '-fsanitize=undefined','-fsanitize-undefined-trap-on-error',
                    '-I',str(ROOT/'firmware'),str(ROOT/'tests/read_execute_wire_consumer.c'),
                    '-o',str(consumer)],check=True)
    data=subprocess.check_output([str(producer)],timeout=5)
    assert len(data)==24
    subprocess.run([str(consumer)],input=data,check=True,timeout=5)
