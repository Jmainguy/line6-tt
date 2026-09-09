# Reader layout retaining installed diagnostics

Offline integration, not packaged or installed. The current device remains on
the live-validated AHB-monitor candidate, USB1/101.

`build_ahb_state_probe.sh --with-live-diagnostics` combines the session-core
reader and root/model/transport guards with the installed AHW1, DTX1 and SWV1
diagnostics. The older task-snapshot build is not substituted for the installed
diagnostic set. All variant flags are explicit for this profile, and the bridge
is compiled before the combined linker enforces final memory ceilings.

The monitor retains address200022c8. Its492-byte code/veneer span occupies what
the older reader layout used for reader state, so this profile explicitly puts
reader state after it, at200024b4. The initialized `.ahb_state` output contains
548 bridge bytes +492 code/veneer bytes +288 reader-state bytes =1328 bytes.
It is no longer an all-zero-state blob: future packaging must preserve code and
initialize the entire span. Existing state-only packaging must not be reused
without extension/validation.

| Region | Bytes | Extent |
| --- | ---: | --- |
| Local code | 2532 | 1001731c..10017d00 |
| Second local bank reader code | 872 | 10089930..10089c98 |
| Bridge, monitor, reader state | 1328 | 200020a4..200025d4 |
| AHB reader code | 2806 | 200025e0..200030d6 |

Local headroom is768 bytes. The remaining physical tail is not automatically
approved for use, and this is session-core integration, not all later USB task/
completion adapters or an active property-binding policy.

Two builds match in all four regions. Actual combined root-patch/session-revoke
execution passes for pristine and in-flight policies under both PRIMASK states
at the new state/code addresses, with whole-bank comparisons preserving monitor
code and unrelated data. The old session-core deterministic byte/ABI regression
still passes. **2 tests in33.07s**, four builds total. No ceilings were widened,
no unresolved symbols/relocations remain, and no hardware command was sent.

Remaining: execute diagnostics/other reader paths in this combined layout,
integrate asynchronous USB lifetime handling and trusted live bindings, package
with exact rollback, then verify the expanded layout on hardware. The successful
492-byte monitor hardware test does not establish acceptance of this larger
reader or prove all AHB memory lifetime/ownership assumptions.

## Diagnostic execution and asynchronous submission fit

The deterministic session-core test now executes50 diagnostic cases on the
actual combined code: monitor ping, AHW1 boundaries (including code/new reader
state), SWV1 object/descriptor boundaries, DTX1 metadata, and wrong index/length/
phase/direction, with both PRIMASK values. Responses and rejection behavior are
exact, all AHB bytes stay unchanged, and stack/output guards hold.
**1 test in16.52s**, including two fresh builds and root-guard cases.

`--with-live-diagnostics-submission` additionally combines the existing setup,
vendor, cancel-task, event-pump and asynchronous submission adapters with these
diagnostics and the root guard. The first build links with existing ceilings:

- local payload2650 bytes,650 headroom;
- reader-bank code872 bytes;
- bridge/monitor/reader-state1344 bytes at200020a4;
- AHB reader code4490 bytes at20002600;
- cancellation/event/submission sections end at20003ecc, leaving308 physical
  AHB bytes before20004000 (not independently approved spare ownership).

Build evidence: `/home/jmainguy/.cache/tt-finish-build.uXpQ9s/tt-ahb-state-probe.YOPKCT/`.
The same50 diagnostic execution cases pass against that build's loaded diagnostic
regions. This does not execute the added asynchronous adapters or prove whole
reader behavior. Only one submission-profile build has been measured so far;
deterministic reproduction and full adapter execution remain pending. Completion/
abort retirement integration, active bindings and packaging are still open.
No device changes or commands occurred during this work.

## Completion integration and root-guard bank correction

`--with-live-diagnostics-completion` adds existing completion code, ingress and
event routing to the retained-diagnostic submission profile. Initial linking
correctly rejected the reader-bank overlap with the reserved metadata region:
the root guard's20 bytes pushed completion past10089ef0. The ceiling was not
changed. Diagnostic-preserving profiles now place that guard in available near
code (`.root_lifetime_near`); historical profiles retain their previous layout.

Current session-core profile: near2552 bytes (748 headroom), reader852 bytes.
Current completion profile: near2670 bytes (630 headroom), reader852 bytes,
completion618 bytes at10089c84..10089eee, event router20003f64..20003f74.
This leaves140 physical AHB bytes, not automatic ownership permission. All
installed diagnostics and lifecycle interception remain present.

Both profiles reproduce across two builds each; all exported binary components
of the completion profile compare equal. Fifty diagnostic execution cases and
actual root/session revocation pass at each applicable relocated layout.
**2 tests in48.40s**. These prove deterministic linkage and those executed paths,
not complete asynchronous completion/abort behavior at the new addresses.
No hardware writes or requests occurred. Full adapter execution, safe bindings,
packaging and hardware acceptance remain open.

## Actual completion resolution and retirement execution

`completion_execution_harness.py` now executes the linked618-byte completion
implementation at its actual combined-profile address, with synthetic owned
submission/event/binding records. Sixteen cases cover both directions: valid
completion, mismatched serial/epoch/code, an unclaimed event, mismatched binding,
an armed-but-not-done slot, and missing quiescence. Resolve does not mutate
ownership; rejected retirement preserves all state; accepted retirement clears
only that direction's slot/binding and the claimed event, retaining serial
history. Duplicate retirement is rejected. Whole-AHB comparisons and bounded
stack/output writes check for unrelated mutation.

Every call starts under the required caller-held PRIMASK guard. Quiescence is
a synthetic trusted input, not a tested hardware fact, and no USB registers or
DMA are emulated here. These tests do not establish IRQ attribution, publish/
claim execution, or the safety of supplying quiescent=1 on the device.

Fresh double-build integration run plus50 diagnostic cases, root guard checks
and16 completion cases passes: **1 test,1 deselected in39.45s**. No live device
requests or changes occurred. Hardware attribution and publish/claim integration
remain the next completion-path evidence gaps.

## Actual completion publication execution

The completion harness now also executes16 publication scenarios on the saved
combined ELF: both directions, normal enqueue, ring-index wrap, occupied binding,
full queue, exhausted event serial, unarmed/done submission and corrupt queue
head. Whole-bank comparisons verify exact queue/slot/binding transitions and
sticky failure flags. A duplicate notification after successful publication
poisons both owners without releasing the submission slot, replacing its binding
or adding another queue record.

Notably, queue-full and serial-exhaustion failures occur after the submission
has transitioned ARMED->DONE. The slot remains owned even though enqueue fails;
failure recovery must not treat an empty/new-event absence as buffer release.
This behavior is checked against actual compiled instructions, not inferred
only from a high-level model. External IRQ exclusion remains assumed, and the
tests do not prove hardware notification attribution or controller quiescence.

The saved combined build in `tt-ahb-state-probe.4Y9MUn` passes all16 prior
resolve/retire cases plus16 publication cases. No firmware implementation or
device state changed. Actual event claiming and IRQ/task integration still need
composed coverage before these paths can be treated as a live-safe reader.

## Composed publication through real event claiming

The completion harness now loads the combined event-pump code as well as the
completion implementation. Four actual instruction chains cover both directions
and unchanged/advanced bus epochs: publish -> task claim -> second claim while
busy -> resolve -> retire. The test no longer seeds an already-active event
for these chains. Current-epoch work returns DISPATCH; advanced-epoch work
returns STALE but retains its old submission identity for explicit retirement.
BUSY preserves the task's private record and AHB state. Both paths release only
the matching slot/binding after synthetic trusted quiescence input.

Publication/retirement run under the required caller guard; the real claim
adapter enters from PRIMASK0, masks its writes, and restores0. Bounded stack and
output writes are checked. No empty-queue wait, hardware completion attribution,
DMA/prime/abort operation or live signal is simulated. The stale path is not
authorized to dispatch or perform I/O merely because it resolves for cleanup.

Saved combined ELF verification now passes16 resolve/retire cases,16 publication
cases and4 full software queue chains. No firmware code or device state changed.
Hardware attribution/quiescence and actual IRQ/task adapters remain required.

### Original-status capture through stock IRQ continuation

The next integration check joined the existing original-status capture route
to the complete pinned stock OUT/IN completion block, rather than stopping
after the first replayed instruction. Eight new ARM execution cases cross
four original dTD tokens with IN-only and simultaneous OUT/IN completion.
They establish that OUT callback/ack remains first, original IN status is
captured before both stock token mutations, the IN callback sees the saved
original record, and stock acknowledgement writes exactly bit 16 afterward.
Stack and inherited interrupt mask are preserved. The combined capture-route
and stock-ack suites pass **116 tests in 1.73 seconds**.

Attribution and device callbacks in these eight cases are still explicit
spies. This is not a production attribution implementation or DMA retirement
proof. The IN capture route still calls an external attribution provider. No
firmware was packaged, installed, or sent to the TT during this check. Phase 6
remains incomplete; the validated AHB diagnostic firmware remains installed.

The OUT attribution adapter no longer embeds the historical submission address.
Its software ownership records are all linker-bound, while the two fixed queue
head identity words remain explicit hardware addresses. A focused ARM execution
test links the exact object twice at both historical `0x20003cac` and current
retained-completion `0x20003ee8` submission addresses. It accepts only the one
coherent CUSTOM/ARMED/observer/descriptor identity and rejects 22 independently
mutated identity, privilege, mask, timeout, and reserved-value cases at each
address without changing ownership memory. Repeated builds are byte-identical,
and the complete OUT IRQ regression remains green: 466 cases total. This closes
the stale-address defect, but it does not install the adapter in the retained
completion image: that profile still lacks the lifecycle takeover, saved OUT
owner, OUT observer, and stock-writer objects which the proof intentionally
requires.

## Validated initial policy activation fits retained profiles

Adding the full eight-descriptor Root-generation validator initially overflowed
the completion profile. The build correctly rejected both reader-bank and AHB
ceilings. The activation wrapper and its 10-byte absolute trampoline now occupy
the retained-diagnostics near bank; persistent reader state and hot-path code
remain at their prior addresses. No ceiling was widened.

The session-core retained profile is now near 2960 bytes (340 headroom), reader
bank 852, state 1328 and AHB code 2866. The completion profile is near 3076
(224 headroom), reader 852, state 1344, AHB code 4550, with completion still at
`0x10089c84..0x10089eee` and event router moved by ordinary AHB layout growth to
`0x20003fa0`. Both profiles reproduce byte-for-byte, execute the retained 50
diagnostic cases and integrated Root revocation, and the completion profile
still passes its composed completion harness. The four-byte service-call patch
is independently deterministic and executed by the initial-policy test.

This resolves the fit regression and initial binding publication offline. It
does not prove EP0/DMA attribution, available hardware stack, masked latency or
live AHB ownership, so the expanded reader remains uninstalled.

The same initial-policy addition exposed a separate, previously untested fit
regression in the complete retained lifecycle profile. Keeping the 396-byte
validator in the near bank displaced its task-loop and flush initializer. It is
now deliberately split into a 72-byte fixed-policy builder at `0x1402d998`, a
104-byte descriptor validator at `0x1402de5c`, a 124-byte generation validator
at `0x1402f074`, and a 90-byte stock-initializer wrapper at `0x1402f94c`; each
occupies an existing bounded SPIFI gap. Only the 10-byte absolute trampoline
remains beside the stock callsite.
No memory ceiling was extended. The task-loop route moved eight bytes to
`0x10017ebc`, still ending before the fixed metadata commit. Constants added to
AHB code move the coherent retained submission table to `0x20003ee8`, matching
the address already covered by the relocated IN and OUT attribution tests.
Equivalent reordering of fail-closed preconditions reduced the read-only OUT
identity checker from 220 to 208 bytes. It now fits at
`0x1402df28..0x1402dff8` and resolves directly to the composed lifecycle
objects. The optional 220-byte stale guard remains at `0x1402d004`; its 60-byte
route moved to `0x1402efb8`. A combined build proves both coexist without an
overlap. Direct execution from the composed image accepts the coherent identity
and rejects mask, privilege, writer, lease, submission, owner, observer,
timeout/result and descriptor corruptions without changing ownership memory.
The deterministic full retained lifecycle layout and its actual diagnostic,
completion, publication, claim/retire, finish, and status-capture execution
suite pass again. This layout is still offline and uninstalled.

The OUT dispatcher has also been converted from historical software SRAM
constants to linker-bound submission, event, binding, status, fault, drain,
receipt and epoch objects. Its full 420-case ARM route/admission/containment/
deferred-service regression passes. This removes another stale-layout hazard,
but the dispatcher route and fault records are not yet placed in this retained
image, so the linked identity checker is not yet reached from the stock IRQ.
