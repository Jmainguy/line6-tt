# Phase 10 SHARC PBEN live-query gate

## Purpose

The remaining SHARC routing ambiguity is whether runtime code writes any DAI
pin-buffer enable register indirectly after the directly decoded initializer
leaves `SRU_PBEN0..3` low. This candidate adds four fixed, read-only query
selectors to the existing stock SHARC operation `0x20`; it is not a routing,
clock, audio, or arbitrary-memory interface.

## Exact candidate

- complete TMF:
  `evidence/derived/firmware/phase10/sharc-pben-query-tmf-v1/candidate.tmf`
- TMF SHA-256:
  `27ed4c0869cf485a5e0e36301b85c091d5f414d8d916a02c946930914ad27a8c`
- decoded image 4 SHA-256:
  `f974dfc81506deee22e6701bf4baa578ec5eb9d35c0ebaaeb26bfccf688ce606`
- decoded image size: 169,672 bytes, identical to stock
- decoded bytes changed: 38
- all other TMF image records: byte-identical to stock 2.61

Queries 4 through 7 map respectively to fixed 32-bit reads of SHARC DM
addresses `0x2478..0x247b`, `SRU_PBEN0..3`. All four enter the same six-word
handler at PM `0x8f51c` and rejoin the existing scalar reply at `0x8f512`.
The handler introduces no IOP or control-register write. Its only store is the
stock scalar-reply stack store. Former query 12 is redirected to the existing
common error/reply path; every other operation and query target is unchanged.
The machine-readable patch map is in the adjacent `manifest.json`.

## Host and volatile reader

The Rust command is deliberately pinned to both hashes and extracts only image
4 from the ten-image archive:

```text
line6-tt --allow-recovery-state-change \
  flash-sharc-pben-snapshot candidate.tmf \
  --confirm-sha256 27ed4c0869cf485a5e0e36301b85c091d5f414d8d916a02c946930914ad27a8c \
  --accept-silent-begin
```

`--accept-silent-begin` is mandatory because this TT has repeatedly exhibited
the updater's silent Begin behavior. It does not weaken artifact validation or
allow another image. Installation is authorized only from physical Tone+Tap
recovery (B+D LEDs), because the only recovered software reset is an unreliable
LPC-only AIRCR reset and no stock software selector for RecoveryCode exists.

After a healthy normal reboot, upload only the deterministic `P8B1` reader:

- file: `evidence/derived/firmware/phase10/pben-query-agent-v1/build1/reader-agent.bin`
- size: 3,776 bytes
- SHA-256:
  `aba344318f7afb1c33e0fe5303fbb3f504641f9439a9bb02c1af2f3c34446c0a`

Its selectors 0 through 3 publish the exact stock messages for SHARC queries
4 through 7. It reuses the proven request-ID, frame ownership, correlated reply
and hook-restoration lifecycle. No SHARC write operation is compiled into this
profile.

## Current live boundary

The bounded normal-mode writer installed image 4 and read the complete
170,184-byte active slot back byte-for-byte. The exact pre-write stock slot and
manifest are preserved under
`evidence/acquisitions/phase10-20260908-image4-pben-tokenfix`. A subsequent
normal boot enumerated as new USB device `001:032`, reported LPC firmware 2.61,
and reset the loader to generation/state/error/fault zero. The exact-hash P8B1
reader returned four successful, request-correlated replies:

- PBEN0 `0x00041041`
- PBEN1 `0x00000001`
- PBEN2 `0x00001000`
- PBEN3 `0x00040000`

This disproves the earlier remaining hypothesis that all final PBEN values stay
low: runtime code does synthesize output enables after the directly decoded
initializer. The values correspond to one-bit enables in the six-bit fields
for DAI pins 1, 2, 3, 4, 6, 13, and 19. Reader teardown left loader state,
error, and fault zero; firmware remained 2.61; ALSA and PipeWire enumerated both
the TT playback and capture endpoints. The correlated transcript is
`evidence/acquisitions/phase10-20260908-pben-live-query/transcript.txt`.

## Acceptance

The gate closes only after all of the following exist in one correlated live
transcript:

1. Exact image-4-only transfer completes through a bounded normal-mode writer;
   recovery Begin is retired because the supplied RecoveryCode body is now
   proven to block inside image-4 backing-stream initialization.
2. Healthy normal boot with stock LPC version 2.61 and idle loader.
3. Exact-hash `P8B1` activation.
4. Correlated replies for all four PBEN registers.
5. Exact reader teardown with loader state/error/fault zero.
6. USB audio enumeration and normal guitar/Bluetooth regression.

All six acceptance items are complete. The user confirmed normal YouTube USB
playback, guitar audio, and phone Bluetooth audio after the live query and
reader teardown. The candidate is therefore `installed=true` and
`live_validated=true`.

## RecoveryCode address correction (2026-09-08)

The old `0x1007e8e0` "missing resident service" conclusion was a coordinate
mapping error. The request-`0x68` callback had been reported at synthetic
`0x100029fc` instead of runtime `0x1000b8fc`; applying the same `0x8f00`
relocation to its BL target yields runtime `0x100877e0`, which is present in
RecoveryCode's supplied `0x10080000..0x10089930` element. It wakes the USB
stream task at `0x100877f0`, which dispatches the complete UUE implementation
at `0x10084a5c`.

Command 6 opens the selected backing stream, writes and flushes a provisional
16-byte header, and only afterward writes the four-byte host result. Image 4
selects the static descriptor `{0x00029000,0x00029001,0x00001000}`. The live
silence therefore occurs during that backing-stream operation. No further
recovery Begin attempt is justified. The installation path is revised to use
the already proven normal-mode loader and a bounded streaming writer with
prewrite acquisition, byte-exact readback, and automatic rollback.
