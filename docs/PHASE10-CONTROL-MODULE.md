# Phase 10 persistent interface-control module

Status: output/guitar journal core and typed host commands implemented offline;
clean/Master composition and live acceptance pending.

## Purpose

Use one scheduler task and one volatile-agent load after the next normal reboot
to expose the user's priority controls over native Linux USB:

1. enter and leave the already measured No-Amp/all-processing-disabled state;
2. mute and unmute the top-level guitar path;
3. read and, for diagnostics only, temporarily override the Main L, Main R,
   Amp Out and Headphone jack-presence mirrors;
4. set/restore the 25 stock Master table positions;
5. retain the existing editor model/parameter transport for tone editing rather
   than duplicating arbitrary DSP-property access in this module.

This module does not expand USB audio descriptors, claim independent output
buses, or change sample rate. Those are separate Phase 10 experiments after
the control plane is live and measured.

## Fixed stock primitives

Only already resolved 2.61 entry points and fixed catalog identities may be
used. Runtime topology checks must precede every session.

| Operation | Stock path | Required verification |
|---|---|---|
| GuitarProc read | `0x10087fc1(service=1,key,record)` | status nonnegative, expected tag, canonical value |
| GuitarProc write | `0x10088029(service=1,key,value)` | synchronous reread after bounded worker delay |
| Root read | `0x10087fc1(service=0,key,record)` | expected tag and canonical/range value |
| Root output write | `0x100879e9(root,fixed_descriptor,&normalized)` | synchronous Root reread |
| Guitar enable | `0x1008807f(canonical)` | synchronous Root reread of `GuitEnable` |
| Amp model | catalog/resolve/select paths already used by Phase 9 | current global ID plus status |
| Master | stock normalized setter and exact 25-entry table | Root reread plus physical correlation before product claim |

No host-supplied pointer, service, property key, descriptor, model identifier,
or arbitrary value is accepted. Commands select only fixed operations.

## Lifecycle and transaction invariants

- One task is created at priority `0x4a`, below DSP reply `0x4b` and EP0
  `0x50`, using the already accepted `0x2000d200..0x2000d800` stack.
- EP0 handlers only validate/arm/queue and copy status. All potentially
  blocking stock calls execute in the worker task.
- Every mutating command consumes a generation-derived one-use nonce before it
  can queue work.
- A command is rejected while another epoch is incomplete.
- First mutation journals the acknowledged original. Repeated changes preserve
  that first original until explicit restore.
- Clean enable journals the original model and all ten enables before changing
  anything. Failure compensates in reverse order immediately.
- Clean disable restores effects in reverse order, then the original model.
- Output, guitar-enable and Master journals are independent, allowing useful
  control while clean mode remains active.
- STOP and retirement fail closed while any journal is live or work is queued.
- Reboot remains the outer recovery boundary because all changes are volatile.
- Status exposes generation, task, phase, pending/completed epochs, every
  journal-valid bit, applied/readback values, and first set/restore errors.

## Fixed command namespace

The loader's request `0x69` / command dispatch remains unchanged. The module
reserves:

| Command | Meaning |
|---:|---|
| `0x180` | arm next mutation; return generation and nonce |
| `0x181` | queue clean enable |
| `0x182` | queue clean restore |
| `0x190..0x197` | set output selector 0..3 to canonical 0/1 |
| `0x198..0x199` | set `GuitEnable` to canonical 0/1 |
| `0x1a0..0x1b8` | set Master table index 0..24 |
| `0x1c0` | queue restoration of every non-clean control journal |
| `0x1d0` | primary status page |
| `0x1d1` | journal/error status page |
| `0x1d2` | preset journal status |
| `0x1d3` | tone journal/changed masks |
| `0x1de` | task-retirement status |
| `0x1df` | request retirement after all journals are restored |
| `0x200..0xb12` | closed tone selector plus 0..100 value; non-continuous controls accept only 0/100 |

Selectors are fixed as Main L, Main R, Amp Out, Headphone. Later disassembly
proved these are physical jack-presence mirrors rather than output controls;
the command range is retained only as an explicitly named diagnostic override.
It is excluded from product profiles. Encoded command ranges avoid accepting
an unbounded payload through EP0.

## Offline gate before one live load

1. Link within the fixed loader window with no relocations or unresolved
   symbols and preserve the stack exclusion assertion.
2. Execute the actual ARM image against stock-function mocks for every command,
   wrong generation, replayed nonce, busy epoch, corrupt topology, setter
   failure, readback mismatch, compensation failure, STOP-with-journal and
   successful complete restoration.
3. Prove host parsing rejects wrong magic/length/generation, noncanonical
   values and inconsistent journal state.
4. Produce deterministic binary/disassembly/layout hashes and strict Rust/C
   test transcripts.

### Offline load candidate — 2026-09-07

`phase10-control-core` now implements first-original scalar journaling,
repeated changes without overwriting that original, acknowledged readback,
automatic compensation after setter/readback failure, and a journal that
remains live when compensation fails. Its native C suite passes.

The actual ARM module connects that core to the four fixed Root output
descriptors and the separately typed `GuitEnable` wrapper. It has one
generation-bound arm, one serialized command epoch, a persistent priority
`0x4a` worker, reverse-order restore-all, STOP/retire journal refusal and a
primary and detailed journal status page. It also composes the already proven
No-Amp plus ten-property clean state as an indefinite, explicitly restored
transaction, and journals the exact 25-entry stock Master table. The binary is
3,620 bytes, has no linked relocations, and builds byte-identically with
SHA-256 `4f521577587f800048a97c96541dcf22300f27e73aa54bfdd69635434772faf1`.

Nine Unicorn tests execute the linked ARM instructions, not a rewritten
state-machine model. They prove output/guitar/Master/clean changes, exact
original restoration, STOP refusal with live journals, one-use nonce
rejection, fixed stack/task parameters, detailed journal reporting, corrupt
topology rejection, and compensation under setter, readback, model-select and
rollback failures. The Rust CLI exposes only named and bounded controls,
requires explicit `--confirm-volatile-write`, validates generation/epoch/status,
and verifies retirement with bounded polling. All 79 Rust tests, nine ARM
tests, the native C suite and strict Clippy pass.

The first live load exposed one over-constrained preflight: Root service word 0
was treated as identity even though the earlier live-proven policy never did.
The corrected v9 predicate is byte-for-byte equivalent in scope to that proven
policy for Root descriptors, while retaining the Phase 9 GuitarProc/Amp and
stack checks.  Deterministic v9 is 3,592 bytes at SHA-256
`e4a56b4e4b39931f7180b3d99c7fb5784ad4695ded351d2fa2d50431f4754730`.

V9 loaded live as generation 11.  One persistent worker in scheduler slot 13
then passed clean enable/restore, guitar disable/enable, all four output
boolean changes with per-change restore, and Master indices 6/12 followed by
exact restoration to original index 4.  Every completed epoch returned zero;
all journals cleared and clean restored model 77/ordinal 75 plus effect mask
`0x3ff`. Ten seconds of simultaneous 48-kHz S32_LE stereo playback/capture
completed while the worker remained healthy. Physical output semantics and
tone/preset support remain separate gates.

## Live gate

After one normal reboot, load once and prove in order:

1. read-only info/status and normal audio;
2. clean enable, USB/physical regression, clean restore;
3. guitar mute/unmute while verifying USB capture and physical outputs;
4. correlate each output-named property one at a time and restore; the later
   static closure identifies all four as jack-presence mirrors, not output
   controls;
5. bounded Master steps at low/mid/original positions with physical level
   correlation and exact restore;
6. tone model/parameter selection through the existing typed editor client;
7. Bluetooth playback plus USB control concurrency;
8. module retirement, normal reboot, Tone+Tap recovery, and stock rollback.

The four output-named booleans are now statically identified as GPIO-derived
jack-presence mirrors and are not labeled routing, mute, or enable. Master
table entries are not labeled dB.
Unsupported or mirrored buses remain documented limitations rather than being
represented as independent controls.

## Consolidated v11 tone candidate

V11 avoids the unresolved blocking opcode-10 state reader. Static control flow
shows that stock service getter `0x10087fc0` and setter `0x10085fb0` resolve the
same catalog keys before using the acknowledged DSP property path; ten of
those keys were already individually live-proven in Phase 8. The candidate
therefore uses a compiled mapping of the 23 allowlisted names to catalog keys
and exact tags. It exposes no raw key, descriptor ID, tag, or value bits.

Continuous controls accept integer percentages 0..100 and are converted to
correctly rounded IEEE-754 normalized values using integer-only code. Boolean
and two-value controls accept only 0 or 100. Each selector has a first-original
raw-bit journal; set and restore require exact typed readback, failures perform
compensation, restore-all walks the tone journals in reverse order, and task
retirement remains forbidden while any tone journal survives. `headphoneState`
and `StudioModeState` are absent from the compiled mapping. Clean mode and tone
journals are mutually exclusive because they overlap the same GuitarProc
properties and clean mode temporarily selects the Bypass amp model.

The 4,948-byte ARM image builds byte-identically at SHA-256
`2d551bae265146e6572d1ab2b18a6a49d957f9caa881706b53bb343dbda6d558`,
fits the 7,168-byte loader window, and has no relocations. Linked-ARM tests
exercise a continuous value, boolean, enum, invalid boolean value, masks and
exact reverse restoration. Together with catalog/allowlist tests, 22 focused
Python tests pass; 79 Rust tests, all auxiliary Rust test binaries, the native
C journal suite and strict Clippy also pass. This is an offline candidate, not
live tone-effect evidence. V10 remains active so the final scheduler slot is
not consumed before a deliberate live gate.
