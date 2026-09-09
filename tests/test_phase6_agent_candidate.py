"""Deterministic permanent loader/update bridge packaging; offline only."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

from ahb_bridge_command_harness import verify_commands
from amplifi_firmware import validate_image
from amplifi_loader_elements import parse_primary_elements
from test_tt_bootloader_stream_execution import (
    test_real_stream_validator_and_loader_compose_for_ahb_extension as execute_image,
)


def symbols(path):
    return {parts[2]: int(parts[0], 16) & ~1
            for row in subprocess.check_output(["llvm-nm", str(path)], text=True).splitlines()
            if len(parts := row.split()) == 3}


def test_agent_loader_candidate_preserves_update_and_boot_paths(tmp_path):
    output = tmp_path / "candidate"
    subprocess.run([sys.executable, str(ROOT / "tools/build_phase6_agent_candidate.py"),
                    str(output)], check=True)
    manifest = json.loads((output / "manifest.json").read_text())
    image = (output / "image-00-decoded.bin").read_bytes()
    base = (ROOT / "evidence/acquisitions/u6-20260831/installed-ahb-word-image-00.bin").read_bytes()
    assert hashlib.sha256(image).hexdigest() == manifest["image_sha256"]
    assert manifest["permanent_code_bytes"] <= 2304
    assert manifest["near_headroom"] >= 996
    assert manifest["state_bytes"] == 604
    assert manifest["noop_agent_bytes"] == 244
    validate_image(image)

    elements = parse_primary_elements(image)
    assert elements[-1].destination <= 0x200020A4
    assert elements[-1].runtime_end == 0x20002303
    state_offset = elements[-1].file_offset_for_runtime(0x200020A4)
    assert image[state_offset:state_offset + 4] == b"TTB3"
    assert image[state_offset + 548:state_offset + 552] == b"MXB1"
    assert image[state_offset + 604:elements[-1].data_end] == bytes(3)

    first = symbols(output / "build1/candidate.elf")
    verify_commands(image, first["phase6_bridge"], base)
    execute_image(0, image)
    assert first["tt_agent_loader"] >= 0x1001731C
    assert first["tt_agent_loader"] < 0x10018000

    # The complete archive retains all protected images after MainCode.
    tmf = (output / "candidate.tmf").read_bytes()
    assert hashlib.sha256(tmf).hexdigest() == manifest["tmf_sha256"]
