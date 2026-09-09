#!/usr/bin/env python3
"""Prove one stock editor setter with durable, exact Bluetooth rollback."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import struct
import time
import zlib

from amplifi_protocol import (
    EditorCommand,
    editor_get_dsp_model_param,
    editor_get_symbol_table_size,
    editor_get_version,
    editor_set_dsp_model_param,
)
from probe_amplifi_rfcomm import connect_with_deadline, make_rfcomm_socket, receive_for
from probe_amplifi_rfcomm_inventory import (
    ADDRESS,
    CHANNEL,
    GUITAR_FLOW_SLOT,
    SYMBOL_CRC32,
    SYMBOL_SIZE,
    TT_261_WIRE_VERSION,
    ReadOnlyEditorSession,
    parse_typed_parameter,
)


JOURNAL_MAGIC = b"EJR1"
JOURNAL_VERSION = 1
FX3_MIX = 0x214
FLOAT_TAG = 4


def encode_journal(slot: int, parameter: int, wire_tag: int, value_bits: int) -> bytes:
    body = struct.pack(
        "<4sIIIII", JOURNAL_MAGIC, JOURNAL_VERSION, slot, parameter, wire_tag, value_bits
    )
    return body + struct.pack("<I", zlib.crc32(body) & 0xFFFFFFFF)


def decode_journal(data: bytes) -> tuple[int, int, int, int]:
    if len(data) != 28:
        raise ValueError("restore journal must be exactly 28 bytes")
    if zlib.crc32(data[:24]) & 0xFFFFFFFF != struct.unpack_from("<I", data, 24)[0]:
        raise ValueError("restore journal CRC mismatch")
    magic, version, slot, parameter, wire_tag, value_bits = struct.unpack("<4sIIIII", data[:24])
    if magic != JOURNAL_MAGIC or version != JOURNAL_VERSION:
        raise ValueError("restore journal identity/version mismatch")
    return slot, parameter, wire_tag, value_bits


def create_journal(path: Path, data: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(descriptor, data)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def get_parameter(session: ReadOnlyEditorSession, slot: int, parameter: int) -> dict[str, object]:
    return parse_typed_parameter(
        session.transaction(
            editor_get_dsp_model_param(slot, parameter), 12, "get_parameter"
        )
    )


def set_parameter(
    session: ReadOnlyEditorSession, slot: int, parameter: int, wire_tag: int, value_bits: int
) -> None:
    result = session.transaction_set_parameter(
        editor_set_dsp_model_param(slot, parameter, wire_tag, value_bits), "set_parameter"
    )
    if struct.unpack("<i", result)[0] != 0:
        raise ValueError(f"stock editor setter returned {struct.unpack('<i', result)[0]}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--candidate-percent", type=int, default=12)
    parser.add_argument("--confirm-volatile-write", action="store_true")
    args = parser.parse_args()
    if not args.confirm_volatile_write:
        raise ValueError("refusing setter without --confirm-volatile-write")
    if not 0 <= args.candidate_percent <= 100:
        raise ValueError("candidate percent must be in 0..100")
    if args.output.exists():
        raise FileExistsError(f"refusing to replace report {args.output}")

    sock = make_rfcomm_socket()
    session: ReadOnlyEditorSession | None = None
    iap_started = False
    report: dict[str, object] = {
        "verified": False,
        "volatile": True,
        "slot": GUITAR_FLOW_SLOT,
        "parameter": FX3_MIX,
        "parameter_name": "FX3Mix",
    }
    failure: BaseException | None = None
    try:
        connect_with_deadline(sock, (ADDRESS, CHANNEL))
        sock.sendall(b"IAP x OK")
        startup = bytearray(receive_for(sock, 1.25))
        sock.sendall(b"IAP x START")
        iap_started = True
        startup.extend(receive_for(sock, 1.25))
        session = ReadOnlyEditorSession(sock)
        session.parser.feed(startup)
        session.open()
        version = struct.unpack("<I", session.transaction(editor_get_version(), 4, "version"))[0]
        size = struct.unpack(
            "<I", session.transaction(editor_get_symbol_table_size(), 4, "table_size")
        )[0]
        if version != TT_261_WIRE_VERSION or size != SYMBOL_SIZE:
            raise ValueError("running editor identity does not match the pinned TT 2.61 target")
        handshake = session.transaction(
            EditorCommand(4, struct.pack("<I", SYMBOL_CRC32)).pack(), 4, "handshake"
        )
        if struct.unpack("<i", handshake)[0] != 0:
            raise ValueError("symbol-table handshake failed")

        if args.journal.exists():
            slot, parameter, wire_tag, original_bits = decode_journal(args.journal.read_bytes())
            set_parameter(session, slot, parameter, wire_tag, original_bits)
            restored = get_parameter(session, slot, parameter)
            if restored["wire_tag"] != wire_tag or restored["value_bits"] != f"0x{original_bits:08x}":
                raise ValueError("recovery restore readback differs from journal")
            args.journal.unlink()
            report.update({"verified": True, "mode": "recovery", "restored": restored})
        else:
            original = get_parameter(session, GUITAR_FLOW_SLOT, FX3_MIX)
            if original["wire_tag"] != FLOAT_TAG:
                raise ValueError("FX3Mix did not return the statically proven float tag")
            original_bits = int(str(original["value_bits"]), 16)
            candidate_bits = struct.unpack(
                "<I", struct.pack("<f", args.candidate_percent / 100.0)
            )[0]
            if candidate_bits == original_bits:
                raise ValueError("candidate must differ from the captured original")
            create_journal(
                args.journal,
                encode_journal(GUITAR_FLOW_SLOT, FX3_MIX, FLOAT_TAG, original_bits),
            )
            try:
                set_parameter(session, GUITAR_FLOW_SLOT, FX3_MIX, FLOAT_TAG, candidate_bits)
                changed = get_parameter(session, GUITAR_FLOW_SLOT, FX3_MIX)
                if changed["wire_tag"] != FLOAT_TAG or changed["value_bits"] != f"0x{candidate_bits:08x}":
                    raise ValueError("changed readback differs from requested candidate")
            finally:
                set_parameter(session, GUITAR_FLOW_SLOT, FX3_MIX, FLOAT_TAG, original_bits)
            restored = get_parameter(session, GUITAR_FLOW_SLOT, FX3_MIX)
            if restored != original:
                raise ValueError("final getter does not byte-match the captured original")
            args.journal.unlink()
            report.update(
                {"verified": True, "mode": "pulse", "original": original, "changed": changed,
                 "restored": restored, "journal_removed": True}
            )
    except BaseException as error:
        failure = error
        report.update({"error_type": type(error).__name__, "error": str(error)})
    finally:
        if session is not None:
            try:
                session.close()
            except BaseException as error:
                if failure is None:
                    failure = error
                    report.update({"error_type": type(error).__name__, "error": str(error)})
        if iap_started:
            try:
                sock.sendall(b"IAP x STOP")
                time.sleep(0.25)
            except Exception:
                pass
        sock.close()
        report["journal_present"] = args.journal.exists()
        report["transcript"] = session.transcript if session is not None else []
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    if failure is not None:
        raise failure
    print(json.dumps({key: value for key, value in report.items() if key != "transcript"}, indent=2))


if __name__ == "__main__":
    main()
