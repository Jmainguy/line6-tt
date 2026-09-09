import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "packaging/line6-tt-clean-monitor-session.sh"


def run_fake(tmp_path, capture="FL", duration="1", fail_route=False):
    binary = tmp_path / "line6-tt"
    binary.write_text('''#!/bin/sh
echo "$*" >> "$CALLS"
if [ "$1" = route-direct-monitor ] && [ "${FAIL_ROUTE:-0}" = 1 ]; then exit 1; fi
exit 0
''')
    binary.chmod(0o755)
    sleep = tmp_path / "sleep"
    sleep.write_text('#!/bin/sh\necho "sleep $*" >> "$CALLS"\n')
    sleep.chmod(0o755)
    calls = tmp_path / "calls"
    env = os.environ | {
        "LINE6_TT_BIN": str(binary), "LINE6_TT_AGENT": "/agent.bin",
        "LINE6_TT_CAPTURE": capture, "LINE6_TT_SESSION_SECONDS": duration,
        "CALLS": str(calls), "FAIL_ROUTE": "1" if fail_route else "0",
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
    }
    result = subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True)
    return result.returncode, calls.read_text().splitlines() if calls.exists() else []


def test_bounded_session_orders_cleanup(tmp_path):
    code, calls = run_fake(tmp_path)
    assert code == 0
    assert calls == [
        "agent-start /agent.bin --confirm-sha256 1969bb44289511fa369ad82f2b4eccf4a9f7ac9073dd8b10fb0e9af504bb4a6e",
        "agent-interface-tone-status",
        "agent-interface-prepare",
        "agent-interface-clean-enable --confirm-volatile-write",
        "route-direct-monitor --capture FL --destination stereo --confirm-feedback-risk",
        "sleep 1",
        "unroute-direct-monitor --capture FL --destination stereo",
        "agent-interface-clean-restore --confirm-volatile-write",
    ]


def test_invalid_capture_fails_before_device_access(tmp_path):
    code, calls = run_fake(tmp_path, capture="bad")
    assert code == 2 and calls == []


def test_route_failure_restores_clean_without_unroute(tmp_path):
    code, calls = run_fake(tmp_path, fail_route=True)
    assert code != 0
    assert calls[-1] == "agent-interface-clean-restore --confirm-volatile-write"
    assert not any(call.startswith("unroute-direct-monitor") for call in calls)
