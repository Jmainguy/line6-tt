# Phase 4 Rust monitor client

Status: **complete offline**.

The native `line6-tt` binary now exposes:

- `monitor-info`
- `monitor-health`
- `monitor-read ADDRESS LENGTH`
- `monitor-snapshot OUTPUT`
- `monitor-diff BEFORE AFTER`
- `monitor-watch --count N --interval-ms N`
- `monitor-reset` and explicitly gated `monitor-reset --device
  --confirm-device-reset`

Every live command supports `--transcript PATH` except the purely offline
snapshot diff. The transcript records request, command, sequence, byte count,
and raw response even when later decoding fails.

The client enforces:

- one 64-byte EP0 request per transaction and a five-second timeout;
- response length 16–64, magic/version, exact body length, CRC32, command, and
  sequence;
- device status zero;
- the two firmware address ranges and physical-gap policy;
- exact snapshot length plus independent SHA-256 for primary and secondary;
- explicit double confirmation before the architectural device reset.

The snapshot format is machine-readable `TTS1`: version, both range lengths,
two SHA-256 digests, then the logical primary/secondary byte concatenation.
Diff output maps logical offsets back to their correct runtime addresses and
does not invent addresses in the physical gap.

Mock tests cover short/fragmented responses, transport timeout, stale command
and sequence, CRC corruption, responses over 64 bytes, nonzero device status,
snapshot corruption, physical gaps, and range overruns. The client also parses
the vectors emitted by the actual C firmware harness.

Verification:

- 34 Rust tests passed;
- strict Clippy passed with warnings denied;
- optimized release build passed;
- all seven command names appear in the release CLI.

The authoritative implementation is `src/monitor.rs`; the USB wiring and CLI
integration are in `src/main.rs`.
