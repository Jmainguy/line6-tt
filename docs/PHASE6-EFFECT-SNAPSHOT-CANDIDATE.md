# Fixed effect-shadow snapshot candidate

2026-08-30: implemented, offline tested, then **installed over USB with full
readback; normal reboot and live execution validation pending**.
Phase 6 remains incomplete. The initial implementation pass made no device
writes; the subsequent installation is recorded below.

## Wire contract

USB vendor request 0x69, IN type 0xc0, command 0x26, index 0, length 16,
setup phase 1 only. Other directions, indices, lengths, phases, or request
numbers do not enter the snapshot implementation.

| Bytes | Meaning |
| --- | --- |
| 0–3 | ASCII FXR1 (ABI version 1) |
| 4–8 | Raw FX1, FX2, FX3, FX4, PostComp bytes |
| 9–11 | Reserved, zero |
| 12–15 | Raw Wah word, little endian |

Reads exactly five volatile bytes from 0x1000553c..0x10005540 and one
aligned volatile word from 0x10007480. These are ordinary fixed SRAM, with
stock writer evidence in [the shadow audit](PHASE6-GUITAR-ENABLE-SHADOWS.md).
No input-selected address, pointer traversal, lock, DSP call, peripheral
read, bridge-state change, or storage write is added by this command.
Writes are restricted to the response buffer and actual-length output.
The existing staging/commit bridge commands are unchanged in source.

The result is non-atomic and mixed-origin local state. Startup reads can
fail without a validity flag; setters update shadows before DSP forwarding.
Never treat zero values as proven DSP bypass or a clean guitar signal.

Rust CLI: `effect-shadows`. Its strict decoder checks exact length, magic,
and reserved bytes, preserves non-boolean raw values, and prints
`source=local_shadow atomic=false dsp_acknowledged=unknown bypass=unproven`.
The installed older firmware does not implement this command; it was not
sent to that firmware. No new sample-rate/routing/write feature is claimed.

## Offline evidence

- `cargo test --locked`: 43 passed, including truncated/oversized frames,
  bad signature/reserved bytes, and raw non-boolean value preservation.
- `cargo clippy --locked -- -D warnings`: passed.
- `tools/build_phase6_slot_bridge.sh`: ARM link and native C host tests pass.
  The new C cases check response guards, unchanged bridge state, all 256
  direction/type values, lengths 0..65 except valid 16, invalid indices,
  phases, and wrong request. Test-only SRAM fixtures replace fixed source
  addresses; this tests response/dispatch logic, not physical memory contents.
- Two full candidate builds produced identical manifests and hashes, and
  each verified unchanged protected resident elements, secondary payload,
  and archive images 1–9.
- Payload is 3,112 bytes at 0x1001731c..0x10017f43, leaving 188 bytes below
  the audited SRAM ceiling. Linker asserts the ceiling and rejects unpackaged
  data sections. Custom identity command 0x25 remains included.
- Decoded image SHA-256:
  `b4b306469e7cebc94801db9159c71b1a0f2ec38b394fa1bc89468655ee526e2a`.
- TMF SHA-256:
  `ffdce06870348e7a0add2a20d27747c7ed09c66989327c624e7fb0a261611f1e`.

Artifacts: `evidence/derived/firmware/phase6/effect-shadows-v1/` contains
the candidate, manifest, disassembly, symbol/section listing, and component
hashes. Build with `build_phase6_slot_bridge_candidate.build()` after setting
its `OUTPUT` to that directory and `ARTIFACT` to
`OUTPUT / "ToneMatchDesktop_v2_61_00_effect-shadows-v1.tmf"`.

The compiled command path at 0x10017590..0x100175ce checks fixed request
fields before reading. Its five-iteration `ldrb` loop uses literal
0x1000553c, and its one `ldr` uses literal 0x10007480; no call instruction
occurs on that path. The common return writes the response length. The
bridge prologue retains its 80-byte frame, including saved registers.

## USB installation result

The live bridge was idle/error-free on USB 001:086. A fresh physically read
active-envelope backup was saved as `effect-shadows-v1/preinstall-active-envelope.bin`
under the Phase 6 evidence directory. Its SHA-256 matches the previously
accepted image: `a9a08ba95ac07bab0a75196e7d9274e854bae041840bc2eb5f03289b5ef6334e`.
The new `bridge-backup` CLI uses exclusive file creation, envelope validation,
disk sync, and disk readback verification. Backup includes the 512-byte slot
header; remove that header in a validated extraction before using it as a
decoded MainCode input for rollback staging.

Follow-up: the validated extraction is now saved as
`effect-shadows-v1/rollback-image-00-decoded.bin` (221,616 bytes), SHA-256
`db3ac644230b495552aa63450a1599da8e6e12bedb473fe11ea8326624bd8f89`.
`tools/extract_bridge_backup.py` required the exact envelope SHA above,
validated outer and inner CRCs and the primary descriptor chain, exclusively
created the output, and verified disk readback. It never accesses USB.
Two unittest cases cover exact extraction/no overwrite and rejecting a wrong
hash or corrupt inner firmware even when its outer CRC and SHA are correct.
System Python lacks pytest; these tests were run with unittest discovery.

USB stage verified all 222,260 bytes by physical comparison. Commit verified
the full active envelope SHA-256:
`aed73ff1d1dac49b59e769a8e16603bfea6597dbf989db3b7f0559ffcc81cc92`.
Final bridge state/error was 3/0. Exact commands and transcribed results are
in `effect-shadows-v1/usb-install.txt`. The release client rebuilt successfully,
all 43 Rust tests passed, and strict Clippy passed after adding backup support.

The currently executing RAM code is still the old image. No software reset
or request to the not-yet-running snapshot/identity implementation was sent.

## Remaining live gate

Revalidate the running bridge and exact active-image hash before staging;
preserve the exact rollback image. Use the proven staged verify/commit/full
readback workflow, then a normal boot and identity check. Validate the new
snapshot and existing health/audio behavior before controlled setting
changes. Software reset remains disallowed by the existing reset audit.
Installation and physical storage readback are now proven, but reboot
stability, snapshot-read correctness, applied DSP effect state, and clean-path
audio acceptance remain unproven. The immediate user action is one normal
power cycle with no recovery buttons held.

On the next continuation, USB remained 001:086 and bridge status remained
3/0 with length 222260, packet 3473 and CRC 0xb93f7c45. This is consistent
with the same pre-reboot runtime; no identity or effect-shadow command was
attempted. Offline rollback preparation above was completed while waiting.

## Repeatable post-boot observation

Run `python3 tools/check_effect_snapshot_boot.py NEW_OUTPUT.json` after a
normal reboot. The script exclusively creates its evidence file, records
the release-client hash and each command's output/status, and preserves
partial evidence on failure. It requires an idle/error-free bridge before
querying identity, requires `jmainguy-2026083001` before the new snapshot,
then captures version, runtime owner, clocks, I2S, USB, DMA, and final bridge
state. It contains no write/reset commands and does not certify audio quality.
Each subprocess has a 45-second deadline; a failure stops further requests.

Three unittest cases passed for exact command order, stopping on pending
reboot/wrong identity, and preserving failure evidence without proceeding.
A live preboot run saved `effect-shadows-v1/preboot-gated-check.json`: it
observed bridge state 3 and stopped after that single existing status request.
The nonzero exit is the intended guard result, not a firmware failure. No
identity or effect-shadow request was sent. Reboot remains pending.

## Native host integrity follow-up

The Rust host now validates MainCode magic, fixed primary/secondary base
addresses, primary split bounds, and both inner CRCs in addition to the
outer slot CRC. Validation runs on envelope creation (before staging),
active-envelope readback/backup, and staged readback before commit.
Previously these host paths checked the outer envelope only; firmware and
offline candidate checks supplied the inner integrity checks. This change
adds host-side rejection before a corrupt image can be staged; it does not
change installed firmware or authorize another installation.

45 Rust tests and strict Clippy pass. Regressions include inner corruption
with a repaired outer CRC, invalid split/header/base fields, truncated inner
headers, and acceptance of the actual stock, candidate, and extracted rollback
images. These checks validate integrity and expected image bases, not a full
descriptor-chain/address-ownership proof; the existing candidate builder and
rollback extractor retain those separate checks. No USB write occurred in
this follow-up.

## Post-reboot observation — 2026-08-30 21:07 UTC

After the user's reboot, USB enumerated as 001:087. The gated read-only
check passed; evidence is `effect-shadows-v1/postboot-check-20260830.json`.
Bridge state was idle/zero before and after all observations. The executing
firmware returned `build_id=jmainguy-2026083001`; stock protocol version
remains 2.61, intentionally separate from the custom identity.
Effect shadows were FX1=0, FX2=0, FX3=1, FX4=1, PostComp=1, Wah=0.
These remain unacknowledged local shadows, not proof of applied DSP bypass.
Companion signature classified image-0-or-1; clock, I2S, USB and all eight
DMA channel snapshots returned successfully. This proves bounded command
response after reboot, not audio stability, clean routing or recovery.
Audio acceptance is explicitly false/pending in the observation record.
The later audio-ring metadata candidate is offline only and was not sent.

## User listening confirmation — 2026-08-30

After the successful custom-build reboot and read-only checks, the user
reported: "audio from pc works, bluetopoth audio from phone works through
it, guitar works through it and sounds great righjt now".
This confirms user-observed PC playback, Bluetooth playback and guitar
operation for the running effect-shadow build. It does not establish a
controlled stability duration, measured clean/bypass response, guitar USB
capture, per-connector routing, volume-knob response, or recovery/rollback.
The earlier machine observation record remains unchanged: its
`audio_acceptance=false` describes that read-only check's scope, not a
contradiction of this subsequent listening report.
