import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def test_c_encoder_to_rust_decoder(tmp_path):
    producer,consumer=tmp_path/'producer',tmp_path/'consumer'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',
                    '-fsanitize=undefined','-fsanitize-undefined-trap-on-error',
                    '-I',str(ROOT/'firmware'),str(ROOT/'tests/read_result_wire_fixture.c'),
                    '-o',str(producer)],check=True)
    subprocess.run(['rustc','--edition=2024',str(ROOT/'tests/read_result_wire_consumer.rs'),
                    '-o',str(consumer)],check=True)
    records=subprocess.check_output([str(producer)],timeout=5)
    subprocess.run([str(consumer)],input=records,check=True,timeout=5)
