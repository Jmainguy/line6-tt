import copy
import json
from pathlib import Path

import pytest

from tools.verify_amplifi_rfcomm_get_version import verify


ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "evidence/acquisitions/phase10-20260908-bluetooth-readonly-v1.json"


def capture() -> dict[str, object]:
    return json.loads(CAPTURE.read_text())


def test_live_body_capture_verifies() -> None:
    report = verify(capture())
    assert report["editor_protocol_version"] == 1
    assert report["property_or_tone_writes_sent"] is False


def test_requires_correlated_reverse_syn() -> None:
    record = capture()
    record["reverse_syn"] = None
    with pytest.raises(ValueError, match="reverse SYN"):
        verify(record)


def test_rejects_changed_version_body() -> None:
    record = capture()
    changed = copy.deepcopy(record)
    packet = next(p for p in changed["version_packets"] if p["payload_hex"].endswith("01000000"))
    packet["payload_hex"] = packet["payload_hex"][:-8] + "02000000"
    assert verify(changed)["editor_protocol_version"] == 2


def test_requires_acknowledged_close() -> None:
    record = capture()
    for packet in record["close_packets"]:
        packet["outer_acknowledgement"] = 3
    with pytest.raises(ValueError, match="acknowledge"):
        verify(record)
