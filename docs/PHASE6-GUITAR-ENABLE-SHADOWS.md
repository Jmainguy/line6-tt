# Guitar enable shadows: requested state, not DSP acknowledgement

Static inspection, 2026-08-30. Phase 6 remains incomplete. No device commands,
RAM writes, firmware installation, or physical restart were used for this work.

## Recovered fixed fields

The stock service setter `0x10085fb0`, service index 1 (GuitarProc), writes
these fixed RAM fields. Property names come from the previously pinned image-5
catalog, not from guesses based on button labels.

| Property | ID | RAM address | Stored width |
| --- | --- | --- | --- |
| FX1Enable | 0x240 | 0x1000553c | byte |
| FX2Enable | 0x23f | 0x1000553d | byte |
| FX3Enable | 0x23e | 0x1000553e | byte |
| FX4Enable | 0x23d | 0x1000553f | byte |
| PostCompEnable | 0x242 | 0x10005540 | byte |
| WahEnable | 0x23c | 0x10007480 | word, with additional state-machine handling |

Literal `0x10086168` contains `0x1000553c`; literal `0x1008616c`
contains `0x10007480`. The five byte stores are directly visible at
`0x100860ca`, `0x100860d4`, `0x100860de`, `0x100860e8`, and `0x100860f2`.
The jump-table bytes at `0x100860c2` are `12 0d 08 03 1b 17`, mapping
the six IDs starting at 0x23d to their branches; 0x241 has no byte store.
The path also requires its catalog mask byte at
`0x1400ffa8 + property_id - 5` to be nonzero. Tags 1 and 2 are accepted;
the stored byte is the input's low byte, **not normalized to 0/1**.

## Why these cannot certify bypass

For the five byte fields, the store and local helper call happen **before**
the call to `0x10087f48` at `0x1008613c`. That function resolves a descriptor
and invokes `0x100830d4`, the write proxy. A descriptor failure or later
transport failure can therefore leave the new shadow value in RAM even
though the requested DSP write did not succeed. The inspected setter does
not restore the previous shadow on a negative result.

The Wah path differs: it stores a full word at `0x10086116` and calls
`0x1008874c`. That helper can rewrite the same word to 0 or 1 based on a
separate state byte at `0x10016408`; it can also return immediately when
that byte is 3. Thus the first store alone is not the final Wah-state
contract. Its meaning still requires the state machine to be resolved.

The getter `0x10087fc0` does **not** read these shadows: it resolves the
descriptor and calls the synchronous remote read `0x10083158` while holding
the service lock. Existing pending-request/wait/cleanup concerns still apply.
Calling this getter is not a passive substitute for a bounded RAM snapshot.

No amp, cabinet, gate, route, or clean-signal conclusion follows from these
six fields. Other writers, initialization, preset-load synchronization,
live freshness, and simultaneous updates remain unverified. A Ghidra
reference scan of the five-byte RAM range returned zero references despite
the proven literal-indirect stores: that result cannot establish exclusive
ownership or absence of other writers.

## Initialization, preset refresh, and additional writers

Follow-up inspection on 2026-08-30 found the following paths by scanning
aligned little-endian words in image 0's primary load elements for the RAM
addresses, then following references to the resulting literal locations.
This is deliberately not described as an exhaustive computed-address scan.

`0x10086a7c` performs service initialization (`0x100884bc`) and eventually
calls `0x100864a4(0)`. The latter calls `0x10016010(selection)`, updates
selection/bank fields when appropriate, and then calls `0x10086330`.
The input-event handler `0x100864f4` also calls `0x100864a4` for its selection
cases 3–6. This links the refresh to startup and selection changes, rather
than just property writes. The exact physical input producing each event is
not established by this call chain.

The refresh at `0x10086330` reads properties in this order:
FX1, FX2, FX3, FX4, PostComp, Wah. All six calls use `0x10087fc0` and the
same stack output record at `sp+4`, with scalar storage at `sp+8`.
Each return is followed by loading that scalar and storing it into the
corresponding shadow, **without testing the getter's return status**.
The five byte stores are at `0x10086394`, `0x100863aa`, `0x100863c0`,
`0x100863d6`, `0x100863ec`; Wah's word store is at `0x10086404`.
Earlier setup errors are checked, but these six read errors are not.
The stack scalar is not explicitly initialized in this function before the
first getter. A failed read that leaves its destination unchanged can thus
copy prior stack contents or the preceding property's value. This is a
static failure-path finding, not a live-injected failure observation.

Additional writer paths:

| Function/path | Action before forwarding a DSP write |
| --- | --- |
| `0x100864f4`, input-event cases 0x10/0xc/0xd/0xa/0xf with event word 3 | Toggle FX1/FX2/FX3/FX4/PostComp shadow; 0 becomes 1, all other byte values become 0 |
| `0x10085efc`, event index 5 | If FX4 shadow is zero, set it to 1 and request FX4Enable=1 |
| `0x10086330`, startup/selection refresh | Overwrite all six fields from synchronous read output, without per-read status checks |

For the toggle paths, raw instructions at `0x10086738..0x100867e2`
show the store preceding `0x10088028`, followed by reloading the shadow
for the local helper. The return from the forwarding call is not checked
in these paths. `0x10088028` itself wraps `0x10087f48` and then publishes
through `0x10087da4`; publication is not conditional on a successful write
in the inspected wrapper. Publication therefore must not be mistaken for
DSP acknowledgement either.

These are **mixed-origin local shadows**: they may contain a requested
setting, a successful readback, or a stale/unsuccessful refresh result.
No provenance or validity field was found in the inspected paths. A raw
snapshot cannot distinguish those origins. Read-policy eligibility and
the strength of the interpretation are separate questions: ordinary fixed
RAM reads need not call any of these mutating or blocking helpers.

## Next read-policy decision

A future fixed snapshot could return the five raw enable bytes and the raw
Wah word, explicitly labelled local shadow state, without traversing a
pointer or initiating a DSP request. These addresses are outside the
installed monitor's approved firmware-read ranges; do not send arbitrary
reads or extend policy based on this note alone. Startup/selection refresh
and the identified writer paths above are now traced. The next implementation
step is a reviewed fixed-address snapshot that labels all fields as raw,
non-atomic, mixed-origin shadow state, with no validity or bypass assertion;
then validate it against controlled effect changes. Applied bypass still
needs DSP-state evidence and the Phase 9 audio measurements.

## Reproduction and source evidence

Source: pinned decoded image 0, SHA-256
`3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e`,
loaded through its descriptor-chain runtime map in the existing Ghidra
`ghidra-image0-element` project. Runs used `-readOnly -noanalysis`.

Artifacts in `evidence/derived/firmware/phase6/`:

- `service-value-access.txt`: complete setter decompilation.
- `guitar-shadow-setter-instructions.txt`: instructions/raw bytes in
  `[0x10086060, 0x10086170)`, including store ordering and literals.
- `guitar-shadow-literals.txt`: six words starting at 0x10086158.
- `guitar-shadow-access.txt`: getter, forwarding setter, local helpers,
  and Wah handler decompilations.
- `guitar-wah-literals.txt`: state byte, shared Wah word, additional flag
  pointers at 0x100887a4..0x100887af.
- `guitar-shadow-ui.txt`: helper event-building paths; no claim here that
  their downstream consumers have been fully identified.
- `guitar-shadow-refs.txt`: limited reference-scan negative result.
- `guitar-shadow-literal-users.txt`: literal references and refresh/event
  writer decompilations, including the startup path.
- `guitar-shadow-refresh-callchain.txt` and `guitar-shadow-refresh-callers.txt`:
  selection-to-refresh calls and forwarding/publication wrapper.
- `guitar-shadow-refresh-instructions.txt`: status-unchecked readback stores.
- `guitar-shadow-toggle-instructions.txt`: toggle stores before forwarding.
- `guitar-shadow-event-handler.txt` and `guitar-shadow-event-instructions.txt`:
  event-index-5 FX4 auto-enable path. Entry 0x10085efc follows the preceding
  function's tail branch and literal and starts with `push {r3-r7,lr}`.
- `guitar-shadow-extra-reader.txt`: initial raw-byte export of that previously
  undisassembled region; superseded for instruction interpretation by
  `guitar-shadow-event-instructions.txt`. It was a writer, not just a reader.
- `guitar-shadow-tuner-transition.txt` and `guitar-shadow-tuner-instructions.txt`:
  preceding 0x10085ed8 routine and boundary evidence; not the FX4 writer.

Use `DumpInstructions.java`, `DumpBytes.java`, `AnalyzeThumbAt.java`, and
`TraceRangeReferences.java` from `tools/ghidra` to regenerate those bounded
exports. Decompiled variable types are secondary evidence; the byte stores,
word store, branch targets, and literal values were checked in raw instruction
output. No live read or dynamic fault injection was performed.
