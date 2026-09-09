# Phase 8 volatile reader port

Date: 2026-09-01

Status: complete for the five-property read-only Phase 8 gate; live activation,
asynchronous replies and exact teardown passed.

## Result

The activation-capable `--with-reply-hook` composition fits without widening
the audited near-RAM gap or the fixed AHB agent window. The earlier
`--with-borrowed-reply` sizing result was obsolete: it omitted the installed
reply interception needed for asynchronous completion.

| Region | Address | Bytes |
| --- | --- | ---: |
| Root agent, policy validator and transactional installer | `0x20002400` | 2,924 |
| Packed reader load image | within agent upload | 1,732 |
| Reader execution gap | `0x10089930..0x10089ff4` | 1,732 |
| Reader runtime state | `0x20003700..0x20004000` | 2,304 |
| Complete Root-profile upload | `0x20002400..0x20003654` | 4,692 |

The reader execution image ends 12 bytes below the audited ceiling
`0x1008a000`. Runtime state ends exactly at `0x20004000`. The linker
fails rather than silently exceeding either boundary or overlapping the load
image and state.

The reproducible artifact is
`evidence/derived/firmware/phase8/volatile-reader-agent/reader-agent.bin`:

```
SHA-256 4011400f9b106b59bd333f179697c02280a11e20060a45686600b0e2719687b3
length  4692 bytes
```

It has an `AGT1` header, ABI 1, entry offset 32 and `P8R1` capability reply.
There are no ELF relocations. Two independent builds are byte-identical.

## Activation and restoration

START performs these operations in order:

1. Reject an already-active agent or any linked-size mismatch.
2. Snapshot all 1,732 bytes occupied by the near execution image.
3. Copy the packed 1,732-byte reader image to `0x10089930`, issue DSB/ISB and
   verify every byte.
4. Clear only the linked reader protocol-state range.
5. Generate seven patch records from hash-pinned stock originals and linked
   replacement templates.
6. Preflight every stock site before the first write, install all patches
   inside interrupt exclusion, issue barriers and verify every replacement.
7. Validate the current Root/service identity, parent/marker/peer and all eight
   runtime descriptors, then publish only the five fixed scalar read bindings.
8. Restore every patch and the near image immediately if either installation
   or Root policy activation fails.

The exact patch sites are reply `0x10082fe8`, close `0x100829d6`, model
`0x10082bd4`, fixed `0x100824cc`, streamed `0x100824fa`, notification
`0x1008257a`, and request ID `0x10082288`. The manifest is generated from the
pinned stock image; none of the original bytes are hand-copied.

STOP first revokes new policy ownership. It refuses to remove code while a
request is PREPARED or INFLIGHT, then restores all seven stock sites in reverse
order, restores the complete near snapshot, applies DSB/ISB and verifies the
result byte-for-byte. A second START is rejected without modifying the active
image; STOP while inactive is idempotent.

## Offline gates passed

- Native transactional installer: install, restore, mismatch/no-partial-write
  and overlap rejection pass with warnings treated as errors.
- Cortex-M3 agent: nine tests pass for exact install/rollback, pristine-site
  mismatch containment, in-flight STOP refusal, `P8R1` bounds, repeated START,
  deterministic output/no relocations, all seven linked branch targets,
  generation-scoped `NOLOAD` state, Root-policy failure rollback, and the USB
  request/result ABI.
- Focused reader/reply regression suite: 33 tests pass for reply-hook ABI,
  combined reply routing, session lifecycle/transactions, stock kick stack and
  pinned stock masks.
- A broader selector reached 115 passes before it was intentionally stopped;
  it selected thousands of historical build variants and provided no stronger
  gate for this composition. The scratch trees it created were removed.

## Live result

The first build was safely rejected before patching because stale `NOLOAD`
state resembled an active flag. Activation was corrected to bind state to the
loader generation, with an emulator regression. The corrected reader then:

1. activated at loader generation 52 and returned exact `P8R1` bounds;
2. prepared and published five requests with monotonically assigned IDs
   `0x80000000..0x80000004`;
3. received five correlated COMPLETE replies with error zero;
4. read Main L `0`, Main R `0`, Amp Out `0`, Headphones `1`, Guitar Enable `1`;
5. stopped cleanly at generation 53 with loader state/error/fault all zero.

After teardown, the TT remained paired/trusted/connected over Bluetooth and
Linux still exposed its stereo-duplex 48-kHz USB audio plus all six PipeWire
ports. No restart, firmware flash, property write or Bluetooth editor command
was used for these reads.

## Live journaled writes

The Root profile now consumes a generation-bound one-use challenge, requires
the latest correlated scalar read to match the selected control, journals the
original before calling the fixed stock writer, and retains that journal until
explicit restoration. STOP also restores a retained journal before removing
hooks. Linux USB live tests passed for Headphones and the separately typed
GuitEnable route:

- Headphones: `1 -> 0 -> 1`, stock statuses `4/4`, both readbacks exact;
- GuitEnable: `1 -> 0 -> 1`, stock statuses `4/4`, both readbacks exact.

Main L, Main R, Amp Out and Headphones share the same validated normalized
setter class; GuitEnable uses its dedicated tag-2 wrapper. This proves output
identity control and guitar mute, not clean bypass.

The monolithic 15-control build was rejected by the linker before live use
because it crossed the fixed load/state boundary. A separate 4,640-byte
`P8G1` GuitarProc profile retains the same hook, lifecycle, journal and
rollback core while validating the current GuitarProc service/object/peer and
the ten exact tag-1 descriptors. Its current artifact is:

```
SHA-256 64b7828dd6556fe49e0ec853beb9f24f276b3385776733587950341a1ac10edf
length  4640 bytes
```

All ten selectors passed live toggle/readback/restore/readback transactions:
FX1, FX2, FX3, FX4, Wah, Volume Pedal, PostComp, Post EQ, Gate and Cab. Stock
statuses were `4/4` throughout and every final value equaled its journal. A
three-bit selector-token defect stopped before writing Gate; four-bit packing
was added, covered in ARM emulation, and Gate/Cab then passed. Every session
ended at loader state/error/fault zero.

Phase 8 still requires the distinct 408-byte No Amp model-load transaction.
No clean-signal claim is made until that model operation and Phase 9 audio
measurements pass.

## No-Amp asynchronous transport gate and live rollback sizing

The model transaction now has two independently tested bounded primitives.
`tt_frame_ring_submit_bounded` admits 1..408 bytes, validates the complete
fixed 512-byte ring accounting before copying, supports wraparound, publishes
the final counter only after the barrier, and leaves metadata unchanged on
insufficient capacity. The original fixed 16-byte API retains its established
null-input behavior. `tt_model_reply_route` claims only the pinned DSP context,
the exact owned high-bit ID, exact borrowed 512-byte buffer identity/capacity,
and a zero-length success or negative error. Positive payload lengths and
foreign/malformed records are not accepted as model acknowledgements.

`build_phase8_model_frame.py` pins image 6 SHA-256
`af1d1933...08ef` and payload SHA-256 `c79555ea...1202a6`. It reproduces the
exact 408-byte No-Amp operation-3 frame (12-byte header/object prefix plus the
396-byte payload). With request ID `0x80000001` and the observed Amp peer, the
frame SHA-256 is `a608f89a...aa0aa`. Twenty-three focused native/ARM/frame
tests pass, and the wider Rust suite remains at 75 passing tests.

A new read-only `P8M1` diagnostic was built twice identically (256 bytes,
SHA-256 `0b8d3ce9...9a74`) and run live in normal mode. It verified Root and
service Root both `0x10004368`, GuitarProc `0x10004388`, Amp service catalog
`0x217`, Amp object `0x100044a8`, descriptors `0x10006c18` with count/capacity
5, peer `0x00315030`, parent GuitarProc, group marker 7, and current global
model 59. It stopped cleanly at loader generation 66 with state/error/fault
zero; no write or DSP request occurred.

Global model 59's catalog record references numeric entry 60. The pinned
numeric index proves that entry is 7,500 bytes (SHA-256
`537e12b0...e9288`), so an exact restore frame is 7,512 bytes and cannot be
published atomically into the 512-byte ring. This rejects an unsafe design
that would atomically apply the 408-byte bypass but depend on host-driven
partial rollback. The remaining implementation must autonomously finish the
stock-equivalent streamed restore after its first header is published, or use
an independently safe stock execution context. No live No-Amp write is
authorized until that rollback continuation is installed and tested.

### Model-worker stack ownership gate

The explicit ARM/QUEUE/STATUS controls are now available in the host CLI so a
queued worker can be observed without automatic cleanup. A live start of the
model worker was rejected before any model operation: it returned diagnostic
status `17`, meaning the candidate stack window `0x2000d480..0x2000d800`
overlaps an existing task. The loader reported `last_status=17` and
`last_fault=0`; the session was then stopped cleanly. No model selector call
or DSP state change occurred. The next gate is a read-only task-table/stack
census to choose a free window, followed by the same ARM → QUEUE → STATUS
sequence.

The follow-up live census read all sixteen 44-byte scheduler records through
the read-only `P8T1` command. Slots 0–12 were stock tasks, slot 13 was the
earlier model worker, and slots 14–15 were free. Slot 13 recorded current SP
`0x2000d7c0`, top `0x2000d800`, priority `0x4a`, and entry `0x20002805`.
This proves the earlier queue reached the stock constructor but remained ready
instead of executing. The USB EP0 task is priority `0x50`; the corrected worker
uses `0x51` so its bounded apply/restore function can preempt EP0 after the
constructor publishes it. The host now also retains an uncertain worker
session rather than issuing loader STOP and clearing code beneath a queued
task. A normal reboot is required once to clear the pre-correction slot 13
before live validation of the corrected worker.

After the reboot, generation 1 proved the stack was free and the worker
started, armed and queued successfully. Its retained status remained phase 2:
task slot 13, original global model 77 / ordinal 75, bypass global 66 /
ordinal 64, applied and final model still 77, with apply/restore status both
untouched (`-1`). Thus no DSP/model write occurred. The missing runtime step
is now pinned to stock code: task construction calls `0x10016744` to rebuild
the priority list but does not request a context switch, because its stock
callers construct tasks during boot. The revised runtime worker calls stock
`0x10009288` after successful allocation; that routine writes PendSVSET.
ARM emulation proves exactly one scheduler kick after a successful constructor,
and the host retains the old queued image until a reboot. Revised worker SHA-256
was `37cbaeb6c744a7acbddfa64fcb84de1c346117cc4a681f0ac94313de8872a7cf`.
The final pre-live build also adds read-only command `P8T2`, which reports the
worker slot's stack pointer/top, flags, entry and next pointer so teardown can
be withheld until task retirement is observed. Its SHA-256 is
`de434c12c9a51e4481d52b35030eaaba65e5a6b56bd97e172e59bef272f81355`.

The PendSV-only candidate then remained at phase 2 with task flags `0x1`,
again without changing model 77. Complete stock-caller review resolves the
remaining lifecycle requirement: every applicable caller follows constructor
`0x10009328` with start-task API `0x1001684c(task_id)`. That API validates the
slot, changes flags from `0x1` to `0x3`, and requests scheduling inside the
stock critical section. The worker now uses that exact API and records its
return status; direct PendSV is removed. ARM emulation proves start is called
once with returned slot 13. Final candidate SHA-256 is
`074e5831e00ca906ce44af4a7308f322b31b43a3d9b78d684d9d2de45d38c8ae`.
