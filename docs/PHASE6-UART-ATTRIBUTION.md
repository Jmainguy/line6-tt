# UART attribution correction — 2026-08-31

Scope: authoritative stock instruction paths, not live module identification.
Source: `evidence/derived/l6ia/image-00-decoded.bin`, SHA-256
`3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e`.
Addresses below are runtime addresses resolved through loader elements.

The earlier label “Bluetooth initializer” for `0x10013548` conflated two
distinct paths. It really opens UART selector 2, but this does not identify
the physical peer as Bluetooth.

| Path | Pinned evidence | Result |
| --- | --- | --- |
| iWRAP-framed adapter | `0x100108da` calls frame helper `0x1000f8b4`; `0x100108e2` sets r0=0; `0x100108e6` calls byte-stream writer `0x1000f8d0` | UART selector 0 |
| Separate initializer | `0x1001356e` sets r0=2; `0x1001357a` calls open `0x1000de24` | UART selector 2 |
| Separate receive path | `0x100135d0` selects 2 for receive `0x1000e09c`, then passes byte to `0x10014348` | Not the previously traced iWRAP receive dispatcher |
| Receiver registration | Initializer calls `0x10014330`; literal `0x10014340` contains callback `0x100141c5`; its entry compares byte to `0xf0` | Distinct parser; physical protocol/peer not yet named |

`tests/test_bluetooth_uart_attribution.py` executes the actual stock byte
writer at `0x1000dfe4` for all four selectors with modeled ready status:
0 -> `0x40081000`, 1 -> `0x40082000`, 2 -> `0x400c1000`,
3 -> `0x400c2000`. Each writes exactly one word to the selected transmit
register and returns success. Register-bank status is modeled, not live
hardware timing. A fifth test pins the call paths and receiver registration.

Together with `test_bluetooth_commands.py`, seven tests passed. Reproduce:

```sh
/tmp/line6-tt-pytest.2lRt3r/bin/python -m pytest -q -p no:cacheprovider tests/test_bluetooth_uart_attribution.py tests/test_bluetooth_commands.py
```

The existing iWRAP vocabulary/framing evidence therefore supports USART0,
not USART2, as the mapped Bluetooth path. This does not establish the
installed module/version, available profiles, pin wiring, or receiver bounds.
It neither rules out additional uses of either UART nor authorizes new UART
reads/writes. No device requests, resets, firmware edits or flashing occurred.
