# iWRAP receive bounds and bounded host decoding

2026-08-31. Phase 6 partial result; no device traffic or firmware changes.

## Existing receive ownership evidence

`tests/test_ahb_serial_placement.py` already pins two 0x408-byte receive
slots at `0x20000000` and `0x20000408`, with selected pointer stored at
`0x10008838`. The receive routine at `0x10010276` reads four header bytes,
then `(header[2] << 8) + header[3] + 1` bytes into the selected slot + 4.
It does not check slot capacity first. The UART ring reader wraps its source
index, not its destination. See `PHASE6-ADDITIONAL-MEMORY.md`, “Normal iWRAP
traffic has a separate, documented bound,” for the existing protocol source.

Compliant frames have zero reserved flags and at most 1023 payload bytes:
1028 total bytes fit the 1032-byte slot. That conditional bound must not be
presented as a stock defensive check or installed-module conformance proof.

## Additional event-classifier finding

Pinned image SHA-256:
`3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e`.
The frame checker `0x1000fb1c` passes payload pointer, output-event pointer,
and decoded length to prefix classifier `0x1000fae0`. At `0x1000fae8`, the
classifier overwrites r2 with a prefix pointer. It compares bytes until a
table prefix ends or differs, without enforcing the supplied payload length.

`tests/test_iwrap_event_bounds.py` executes the actual stock classifier with
the pinned code and prefix data loaded through their runtime loader elements.
All 16 complete table prefixes agree with the new host decoder, preserving
table order. A separate isolated test supplies memory containing `OK\r` but
declares length 1: stock returns event 0 and reads beyond that length. This
demonstrates the helper's missing length contract, **not** a reachable valid
whole-frame exploit, live corruption, or proof of an overread outside SRAM.
In a complete frame, trailer placement and caller state also constrain bytes.

## Bounded offline decoder

`tools/decode_iwrap_frame.py` accepts exactly one copied frame, requires the
stock hash for its vocabulary, and checks marker, zero reserved flags,
5..1028-byte total size, exact declared length and complemented trailer.
Only bytes inside the payload participate in prefix matching. It reports
control/data kind and event index/prefix without interpreting parameter
strings as verified module capabilities. Unknown control event is 16;
data event is 17. The CLI reads at most 1029 bytes and rejects trailing data.

```sh
python tools/decode_iwrap_frame.py /absolute/path/to/copied-frame.bin
```

This tool does not read a device, consume the UART, follow pointers or accept
an arbitrary-memory command. No current AHW1 snapshot covers these slots:
its range starts at `0x200020a4`, after both slots. Do not reinterpret those
existing Bluetooth-time captures as received Bluetooth frames.

## Verification and next live requirement

32 tests passed across `test_iwrap_event_bounds.py`,
`test_bluetooth_uart_attribution.py`, `test_bluetooth_commands.py`, and
`test_ahb_serial_placement.py` using the existing pytest environment.

Next acquisition must use a fixed, bounded snapshot of the stock-owned
receive slots/selection metadata, not the destructive UART FIFO. A copied
frame may be stale or torn even if its marker/length/trailer are plausible;
known-state correlation and snapshot consistency must be established before
claiming live event state. No acquisition command has been installed by
this work. Module model/version, profile support, event parameter semantics
and the full Bluetooth gate remain incomplete.
