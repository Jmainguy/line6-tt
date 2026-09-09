import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def compile_run(tmp_path, source):
    binary = tmp_path / source.stem
    subprocess.run([
        "cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
        "-fsanitize=undefined", "-fsanitize-undefined-trap-on-error",
        "-I", str(ROOT / "firmware"), str(source), "-o", str(binary)
    ], check=True)
    subprocess.run([str(binary)], check=True, timeout=15)


def test_variable_ring(tmp_path):
    compile_run(tmp_path, ROOT / "tests/frame_ring_variable_test.c")


def test_model_reply(tmp_path):
    compile_run(tmp_path, ROOT / "tests/model_reply_test.c")
