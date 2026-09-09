import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "packaging/line6-tt-profile-session.sh"


def fake(tmp_path):
    binary = tmp_path / "line6-tt"
    binary.write_text("""#!/bin/sh
echo "$*" >> "$CALLS"
exit 0
""")
    binary.chmod(0o755)
    calls = tmp_path / "calls"
    env = os.environ | {"LINE6_TT_BIN": str(binary), "LINE6_TT_AGENT": "/agent.bin",
                        "LINE6_TT_PROFILE": "/profile.json", "CALLS": str(calls),
                        }
    subprocess.run(["sh", str(SCRIPT)], env=env, check=True)
    return calls.read_text().splitlines()


def test_loads_prepares_v13_and_validates_first(tmp_path):
    assert fake(tmp_path) == [
        "interface-profile-validate /profile.json",
        ("agent-start /agent.bin --confirm-sha256 "
         "1969bb44289511fa369ad82f2b4eccf4a9f7ac9073dd8b10fb0e9af504bb4a6e"),
        "agent-interface-tone-status",
        "agent-interface-prepare",
        "interface-profile-apply /profile.json --confirm-volatile-write",
    ]
