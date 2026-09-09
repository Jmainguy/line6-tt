# DSP TX metadata snapshot: offline implementation

Update: now committed to storage; reboot/runtime validation pending. See
`PHASE6-DSP-TX-INSTALL.md`. The previously booted task-snapshot image
does not implement this command; do not send it until candidate identity
and successful boot have been established.

Request: vendor IN 0xc0, request 0x69, command 0x29, index zero,
length exactly 36, callback phase 1. Response: `DTX1` followed by exactly
32 volatile bytes from 0x10003fcc..0x10003fec (half-open).
This is the DSP stream's fixed TX metadata, not payload data or MMIO.
Source and field evidence: `PHASE6-DSP-TRANSMIT-BOUND.md`.
The copy is non-atomic and follows no pointers. It calls no stock helper,
takes no mutex, and makes no firmware-state or hardware write. Response
buffer and returned length are its only destinations.

Native command `dsp-tx-snapshot` uses a two-second USB timeout and accepts
only a 36-byte DTX1 response. It preserves all eight raw words and labels
the observation non-atomic and not authorization for submission. The
existing offline `decode_dsp_tx_ring.py` interprets those 32 metadata bytes.

Firmware tests cover correct raw words and guard bytes, every invalid
16-bit length/index, all wrong request types, phases 0/2/3, wrong request,
and unchanged output/actual/state on rejection. Rust tests cover exact
raw-word retention, every truncated length, oversize and corrupt magic.
All 50 Rust tests, strict all-target Clippy, release build and both firmware
host suites passed. Host tests do not prove actual SRAM load behavior.

Task-enabled payload: 3,268 bytes, end 0x10017fe0, 32 bytes headroom.
SHA-256: `4322869bd5b5c0e2388da95d1a4d84977fbebd8280c697d4ab96f068292827bd`.
Two builds compared identical. Temporary builds:
`/tmp/tt-dsp-tx-build-20260830` and `/tmp/tt-dsp-tx-verified-20260830`.
The bridge frame remains 80 bytes. Linked setup checks at 0x10017546..58
compare exact setup words; the successful path checks phase before its
fixed byte-copy loop. Source literal 0x1001787c is 0x10003fcc.

Next: package two deterministic candidates with preserved companion images,
record durable installation/rollback artifacts, finish linked-path and
stack audit, and only then consider a guarded installation. No live DSP
operation or phase-gate completion is implied by this implementation.
