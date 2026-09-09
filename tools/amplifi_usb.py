#!/usr/bin/env python3
"""Guarded USB inspection/probing CLI for Line 6 AMPLIFi TT."""

from __future__ import annotations

import argparse
import sys
import time

try:
    from tools.amplifi_protocol import editor_stream_open, firmware_stream_open, link_packet
except ModuleNotFoundError:
    from amplifi_protocol import editor_stream_open, firmware_stream_open, link_packet

VID = 0x0E41
PID_TT = 0x5064


def format_tonematch_version(raw: int) -> str:
    """Format the packed BCD-like version used by AMPLIFi firmware."""
    major = (raw >> 24) & 0xFF
    minor_tens = (raw >> 20) & 0x0F
    minor_ones = (raw >> 16) & 0x0F
    return f"{major}.{minor_tens}{minor_ones}"


def _usb():
    try:
        import usb.core
        import usb.util
    except ImportError as exc:
        raise SystemExit("PyUSB is required: install python3-pyusb") from exc
    return usb.core, usb.util


def find_tt():
    core, _ = _usb()
    device = core.find(idVendor=VID, idProduct=PID_TT)
    if device is None:
        raise SystemExit("AMPLIFi TT 0e41:5064 not found")
    return device


def info(_args) -> int:
    device = find_tt()
    _, util = _usb()
    def usb_string(index: int) -> str:
        if not index:
            return ""
        try:
            return util.get_string(device, index) or ""
        except (ValueError, OSError):
            return ""

    print(f"{device.idVendor:04x}:{device.idProduct:04x} {usb_string(device.iProduct) or 'AMPLIFi TT'}")
    # Configuration descriptors are readable from enumeration even when the
    # caller lacks permission to open/claim the device.
    for interface in device[0]:
        endpoints = ", ".join(f"0x{ep.bEndpointAddress:02x}" for ep in interface)
        label = usb_string(interface.iInterface)
        print(f"interface {interface.bInterfaceNumber}: {label or '-'} [{endpoints or 'no endpoints'}]")
    return 0


def listen(args) -> int:
    device = find_tt()
    core, util = _usb()
    interface, endpoint = (1, 0x82) if args.pipe == "message" else (0, 0x81)
    util.claim_interface(device, interface)
    try:
        deadline = time.monotonic() + args.seconds
        while time.monotonic() < deadline:
            try:
                data = bytes(device.read(endpoint, 512, timeout=250))
                print(data.hex())
            except core.USBTimeoutError:
                pass
    finally:
        util.release_interface(device, interface)
    return 0


def update_status(_args) -> int:
    """Read one packet from the updater's vendor control transport."""
    device = find_tt()
    # Recovered from Line 6 Updater 1.28: vendor/device IN, bRequest 0x68,
    # wValue=wIndex=0, in chunks no larger than 64 bytes.
    data = bytes(device.ctrl_transfer(0xC0, 0x68, 0, 0, 64, timeout=5000))
    print(data.hex())
    return 0


def tone_version(_args) -> int:
    """Query TONEMATCH_CMD_VERSION through the USB control endpoint."""
    device = find_tt()
    # Recovered from L6AmplifiDevice's version query in Updater 1.28:
    # request=1, vendor, IN, device, value=index=0, response length=4.
    data = bytes(device.ctrl_transfer(0xC0, 0x01, 0, 0, 4, timeout=5000))
    if len(data) != 4:
        raise SystemExit(f"expected 4 version bytes, received {len(data)}")
    raw = int.from_bytes(data, "little")
    print(f"version={format_tonematch_version(raw)} raw=0x{raw:08x} bytes={data.hex()}")
    return 0


def service_open(args) -> int:
    wire = firmware_stream_open() if args.service == "firmware" else editor_stream_open()
    if args.link:
        wire = link_packet(wire)
    print(wire.hex())
    if not args.send:
        print("dry run; pass --send to transmit this read-only session-open frame", file=sys.stderr)
        return 0
    device = find_tt()
    core, util = _usb()
    interface = 0 if args.pipe == "control" else 1
    out_endpoint = 0x01 if args.pipe == "control" else 0x02
    util.claim_interface(device, interface)
    try:
        try:
            written = device.write(out_endpoint, wire, timeout=2000)
        except core.USBTimeoutError as exc:
            raise SystemExit(
                f"{args.pipe.title()}Pipe timed out. Power-cycle the TT before another attempt; "
                "a host USB reset may not clear device-side backpressure."
            ) from exc
        print(f"wrote {written} bytes", file=sys.stderr)
        deadline = time.monotonic() + args.seconds
        while time.monotonic() < deadline:
            try:
                data = bytes(device.read(out_endpoint | 0x80, 512, timeout=250))
                print(data.hex())
            except core.USBTimeoutError:
                pass
    finally:
        util.release_interface(device, interface)
    return 0


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(required=True)
    p_info = commands.add_parser("info", help="show descriptors without claiming an interface")
    p_info.set_defaults(func=info)
    p_listen = commands.add_parser("listen", help="perform an IN-only bulk listen")
    p_listen.add_argument("--pipe", choices=("control", "message"), default="message")
    p_listen.add_argument("--seconds", type=float, default=3)
    p_listen.set_defaults(func=listen)
    p_status = commands.add_parser(
        "update-status", help="read one packet from the official update-mode control transport"
    )
    p_status.set_defaults(func=update_status)
    p_version = commands.add_parser(
        "tone-version", help="read TONEMATCH_CMD_VERSION over the official control transport"
    )
    p_version.set_defaults(func=tone_version)
    p_open = commands.add_parser("editor-open", help="build or send a recovered service stream open")
    p_open.add_argument("--service", choices=("editor", "firmware"), default="editor")
    p_open.add_argument("--send", action="store_true", help="actually transmit; otherwise dry-run")
    p_open.add_argument("--pipe", choices=("control", "message"), default="message")
    p_open.add_argument("--link", action="store_true", help="add the recovered robust-serial envelope")
    p_open.add_argument("--seconds", type=float, default=3, help="response-listen duration")
    p_open.set_defaults(func=service_open)
    return result


if __name__ == "__main__":
    args = parser().parse_args()
    raise SystemExit(args.func(args))
