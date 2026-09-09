import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from tools.probe_amplifi_rfcomm import output_paths, write_connect_failure


def test_output_paths_refuse_existing_json(tmp_path: Path) -> None:
    output = tmp_path / "probe.json"
    output.write_text("existing\n")

    with pytest.raises(FileExistsError, match="refusing to replace"):
        output_paths(output)


def test_output_paths_refuse_existing_binary(tmp_path: Path) -> None:
    output = tmp_path / "probe.json"
    output.with_suffix(".bin").write_bytes(b"existing")

    with pytest.raises(FileExistsError, match="refusing to replace"):
        output_paths(output)


def test_connect_failure_record_proves_no_payload(tmp_path: Path) -> None:
    output = tmp_path / "probe.json"
    write_connect_failure(
        output,
        address="00:07:80:9E:84:C9",
        channel=1,
        started=0.0,
        error=TimeoutError("bounded timeout"),
    )

    record = json.loads(output.read_text())
    assert record["status"] == "rfcomm_connect_failed"
    assert record["error_type"] == "TimeoutError"
    assert record["payload_bytes_sent"] == 0
    assert record["iap_bytes_sent"] == 0
    assert record["framed_bytes_sent"] == 0
