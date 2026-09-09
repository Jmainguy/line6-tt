# Phase 1 completion audit

This audit follows the objective and `USB-DIAGNOSTIC-MONITOR-PLAN.md` literally.
Passing a narrower check does not satisfy a missing live requirement.

## Requirement matrix

| Requirement | Authoritative evidence | Status |
|---|---|---|
| Native or independently verified lower-level flash method | `tools/write_replacement_card.py`; complete write/readback JSON; byte-identical dual acquisitions | **Proven** |
| Two independent original-card acquisitions | Both 3,965,190,144 bytes, SHA-256 `d4cb3f79f15269f85c015b2d66a343c05768893e3121e9d9329f8c25f153422b`, full `cmp` equality | **Proven** |
| Pinned byte-identical stock image | `tt-stock-261-built.img`, same size and SHA as both acquisitions; pinned L6IA SHA `1466963c63840c88d9cd38a53c268bf191704c48dec97d5ae998aa46d02f85cd` | **Proven** |
| First physical stock install and full readback | `tt-stock-write-1.txt`, target/source/readback all `d4cb3f79...3422b` | **Proven** |
| First normal boot USB/version/audio topology | E111 and `tt-stock-install-1-normal-boot.txt` | **Proven** |
| First normal boot physical behavior (supporting, not a Phase 1 gate) | User reported normal behavior; USB/UAC2 topology is captured. A connector-by-connector analog measurement belongs to the later clean-path phase. | **Sufficient for Phase 1** |
| First Tone+Tap recovery protocol/device/inventory | E112 and its live transcript/physical observations | **Proven** |
| Second physical stock reflash/rollback and full readback | `tt-stock-write-2-preflight.txt`: pre-write exact v2 `ca05d322...b0e2`; `tt-stock-write-2-result.json`: all bytes exact stock `d4cb3f79...3422b` | **Proven** |
| Second normal boot USB identity/version/audio | `tt-stock-install-2-normal-boot-pre-version.txt` and `tt-stock-install-2-normal-boot-version.txt`: `0e41:5064`, five interfaces, stereo duplex 48-kHz/24-bit host topology, stock version 2.61 | **Proven** |
| Second normal boot physical behavior (supporting, not a Phase 1 gate) | User reported a healthy boot; after recovery the unit returned to normal mode and again reported stock 2.61 | **Proven** |
| Second Tone+Tap protocol/device/inventory | `tt-stock-install-2-recovery-boot.txt`: `01 04 04 04`, product 10, IDs 0--5 all healthy 2.61 target 4, types `[2,3,2,2,6,6]`, clean teardown | **Proven** |
| Second Tone+Tap LED/ring/control observation | User observed B+D lit and red, white, and pink master-ring states; afterward the device returned to normal mode | **Proven** |
| Exact commands, hashes, disassembly, USB state, versions, recovery observations recorded | Evidence ledger, `PHASE1-RESULT.md`, and immutable first/second artifacts | **Proven** |
| No repeated disproven Begin/command-7 or pre-gate custom transmission | No such request during second write; request-1 paths disabled after E123 | **Maintained** |

## Second normal-boot capture

After the stock card is reinstalled and the TT is powered normally, capture:

```sh
date --iso-8601=seconds
lsusb -d 0e41:5064
lsusb -t
target/release/line6-tt info
target/release/line6-tt audio-info
```

Ordinary enumeration was confirmed first. The request-1 guard was then changed
back to the original four-byte stock version request, the release binary passed
all 30 Rust tests and strict lint, and the freshly booted second install returned
`version=2.61 raw=0x02610000`. No custom request was issued.

Connector-by-connector clean-path and routing measurements are explicitly part
of phases 6--10, not the Phase 1 install/rollback gate. Phase 1 requires normal
boot, USB/audio topology, version, recovery, and rollback evidence; all are now
captured.

## Second Tone+Tap capture

The second install was booted while holding Tone+Tap and only these commands
were run:

```sh
date --iso-8601=seconds
lsusb -d 0e41:5064
target/release/line6-tt update-protocol
target/release/line6-tt update-device-info
target/release/line6-tt update-inventory --allow-recovery-state-change
```

The exact invocation accepted the option after `update-inventory`. It returned
protocol `01 04 04 04`, product 10, image IDs 0--5, target 4, version 2.61, and
types `[2,3,2,2,6,6]`, then cleanly ended the session. B+D were physically
observed. No handshake, Begin, command 7, or custom request was run.

## Completion rule

Both live acceptances are preserved. Phase 1 is complete. This proves the
stock installation/rollback safety gate; it does not by itself prove that the
offline v3 bridge has a correct firmware-side storage binding.
