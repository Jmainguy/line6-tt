# Phase 8 bounded FX1 write gate

Status: **first write class passed live on 2026-09-01.**

The first Phase 8 agent implements one operation only: invert the current FX1
enable state for 64 firmware ticks and restore it before the USB request
returns. It accepts no address, property, value, or duration from the host.
Command 19 creates a generation-bound, one-use challenge; command 20 consumes
that challenge before touching state. The permanent loader remains an IN-only,
fixed-window agent transport and has no direct hardware-write primitive.

The implementation mirrors the stock front-panel instruction order at
`0x1008675a..0x10086772`: store the new byte at `0x1000553c`, then call the
stock wrapper at `0x10088028` with service 1, property `0x240`, and the byte
value. It journals the original byte and performs the same store/call sequence
with that original value after the fixed delay. The 32-byte `P8R2` result
contains the operation status, both stock call statuses, and both shadow
readbacks. The host rejects the operation unless set and restoration are both
verified, and always stops the volatile agent.

The initial V1 live attempt failed closed because it incorrectly expected the
service wrapper to update the local shadow. The wrapper returned non-error but
the agent's readback check failed; restoration still ran, the agent stopped,
and a post-snapshot showed no effect or preset change. V2 corrected the order
from the exact stock instructions and retained diagnostic output on operation
failure.

Live V2 result from D:

- original `0`, requested `1`
- set status `4`, set shadow `1`
- restore status `4`, restored shadow `0`
- agent stopped with loader state 0
- pre/post ADS2 differences were limited to advancing DSP transport cursors;
  effect shadows, preset words, I2S state, and both audio-ring records matched

Artifacts and evidence:

- `evidence/derived/firmware/phase8/control-agent-v2/control-agent.bin`
- size 380 bytes
- SHA-256 `323bc71eef94c88534b3dd7c915014e98d883344e413176fd951367284a81072`
- `evidence/acquisitions/phase8-20260901/fx1-pulse-pre.ads`
- `evidence/acquisitions/phase8-20260901/fx1-pulse-failed-post.ads`
- `evidence/acquisitions/phase8-20260901/fx1-pulse-v2-post.ads`

This passes timeout/self-expiry and rollback for the **boolean service-property
write class only**. It does not authorize routing, gain, mute, clock, DMA,
flash, or arbitrary-address writes. Each distinct class still needs its own
journal, expiry, restoration, and live gate.

## Five-stage boolean transaction (V3)

The same proven boolean class is now extended to the five adjacent stock
shadows whose front-panel setter and restore order are authoritative: FX1,
FX2, FX3, FX4 and PostComp (`0x240`, `0x23f`, `0x23e`, `0x23d`, `0x242`). The
command accepts no count, property, value, address or duration. After consuming
the generation-bound one-use challenge, it journals all five canonical bytes,
requests zero for each, waits exactly 64 ticks only if every set passed, and
restores every touched property in reverse order. Forward failure skips the
delay but still compensates; untouched shadows are checked against the journal.

Two independent ARM builds are byte-identical: 860 bytes, SHA-256
`f73e63ec50f3504250048a40e43349fcd91d3f90e88166fc114442ff38dc9561`.
The host requires set and restore masks `0x1f`, zero first-error fields, a
canonical original mask and the fixed duration, then stops the agent on both
success and error. C tests cover success, forward failure, reverse restoration,
noncanonical input and bounds; Rust mock tests cover challenge, exact reply and
stop behavior.

The live V3 result was:

- original mask `0x1e` (FX1 off; FX2, FX3, FX4 and PostComp on)
- set-verified mask `0x1f`
- restore-verified mask `0x1f`
- both first-error fields zero
- agent state 0/error 0 after the operation
- pre/post ADS2 snapshots differed only in six advancing DSP transmit cursor
  words; all effect shadows, preset words, I2S state and audio rings matched

Artifacts:

- `evidence/derived/firmware/phase8/control-agent-v3/build1/control-agent.bin`
- `evidence/acquisitions/phase8-20260901/effect-group-v3-pre.ads`
- `evidence/acquisitions/phase8-20260901/effect-group-v3-post.ads`

This advances the clean-path dependency but does not claim a clean path:
VolumePedal, PostEQ, Gate, Cab, Wah and the No Amp model require separately
proved state ownership/readback. Output switches and GuitEnable remain distinct
write classes and are not authorized by this result.
