#!/usr/bin/env python3
"""Verify the physical loader-v2 commit and its exact installed-v1.1 rollback."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from slot_bridge_v3 import validate_main_slot_envelope


PRE_ENVELOPE_SHA = "f23f325390073818de78fc3b2e1022695176d4c4de766c2ffd720a09431f0126"
PRE_PAYLOAD_SHA = "65f5159fd1c2fe060cc1b58a01a9896317f6348911074858dc141bbb7ab76fff"
POST_ENVELOPE_SHA = "63aec092ce0623d9ee505122513a7c8545a15719674ca2057ab71c7e060edb50"
POST_PAYLOAD_SHA = "a759dfbadb81adc5fda7cf160ef77770d964dc16b7c1c1973f19a35f3a0cde97"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    live = root / "evidence/derived/firmware/phase10/live-20260907"
    candidate = root / "evidence/derived/firmware/phase10/agent-loader-v2-candidate"
    known_v1 = root / "evidence/derived/firmware/phase6/agent-loader-v1.1-20260901/image-00-decoded.bin"
    pre_envelope_path = live / "33-loader-v2-preinstall-backup.bin"
    pre_payload_path = live / "33-loader-v2-preinstall-active-decoded.bin"
    post_envelope_path = live / "34-loader-v2-postcommit-backup.bin"
    post_payload_path = candidate / "image-00-decoded.bin"
    manifest_path = candidate / "manifest.json"

    pre_envelope = pre_envelope_path.read_bytes()
    post_envelope = post_envelope_path.read_bytes()
    pre_payload = validate_main_slot_envelope(pre_envelope)
    post_payload = validate_main_slot_envelope(post_envelope)
    assert sha(pre_envelope) == PRE_ENVELOPE_SHA
    assert sha(pre_payload) == PRE_PAYLOAD_SHA
    assert pre_payload == pre_payload_path.read_bytes() == known_v1.read_bytes()
    assert sha(post_envelope) == POST_ENVELOPE_SHA
    assert sha(post_payload) == POST_PAYLOAD_SHA
    assert post_payload == post_payload_path.read_bytes()
    manifest = json.loads(manifest_path.read_text())
    assert manifest["image_sha256"] == POST_PAYLOAD_SHA
    assert manifest["base_sha256"] != PRE_PAYLOAD_SHA

    report = {
        "verified": True,
        "preinstall_envelope_sha256": PRE_ENVELOPE_SHA,
        "installed_v1_1_rollback_sha256": PRE_PAYLOAD_SHA,
        "postcommit_envelope_sha256": POST_ENVELOPE_SHA,
        "installed_v2_payload_sha256": POST_PAYLOAD_SHA,
        "inner_and_outer_crc_valid": True,
        "rollback_is_physical_preinstall_image": True,
        "candidate_base_is_not_mislabeled_as_installed_rollback": True,
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
