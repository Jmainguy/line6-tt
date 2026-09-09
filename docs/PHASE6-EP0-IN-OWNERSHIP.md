# EP0 IN ownership and stock continuation audit

## Handoff audit: stall is not retirement

### OUT status stage is still an unimplemented integration requirement

Combined external-controller variant (2026-08-31): opt-in
`--with-spifi-metadata-lifecycle-shared-core` places the shared controller
check at 1402f700. The finish caller grows, so this variant moves its entry
from 1402e508 to 1402e4d4, using the gap immediately after the smaller shared
completion decision. Link assertions validate the preceding section and the
e600 continuation boundary; no overlap check was disabled. The variant symbol
is appended after other build-mode link flags to avoid being overwritten.
Tests now load and enter the correct relocated finish code.

Build `.EYjfWN` ELF SHA256
`6aa9e66cbaa14683878d2d9f734bbbfaa3f182213e646c950f9091084ecedc14`
uses **9312 bytes** in the candidate region, **60 more** than shared-flush-only
9252. It passes all six lifecycle execution groups in **5.02s** after updating
the fixture's formerly hard-coded finish entry. This is not a size saving;
the shared-flush-only build remains the smaller measured baseline. Potential
cross-recovery reuse requires a final combined link before any credit, and
neither variant is an installable candidate. No TT access or installation.

External controller-idle check for recovery callers (2026-08-31): the
unchanged controller check supports opt-in TT_SHARED_CONTROLLER_IDLE and a
single TT_DEFINE_CONTROLLER_IDLE compilation. The connected variant links
that body at provisional 1402ea00, with explicit nonoverlap against the
diagnostic drain and shared flush. Reconciliation and retirement execute
the real shared function; **60 connected scenarios pass in 5.16s**.

Recovery-only region code is **4418 bytes**, eight more than shared flush/
validation alone. Compiled service frame is 232 bytes, up eight; its variant
has an explicit increased executed-stack ceiling, preserving all original
variant checks. This is NOT a standalone size saving. Cross-lifecycle sharing
has not yet been linked or credited, and the existing combined lifecycle
still emits its own controller check. Exact controller reads, SETUP brackets,
owner retention on veto and retirement behavior remain covered by connected
cases. No TT access, final memory placement or firmware installation occurred.

Recovery callers use shared flush/validation bodies (2026-08-31): a new
connected shared-flush variant compiles recovery callers against both external
policies. Helper placements are 1402e800 (validation) and 1402e880 (flush),
mutually exclusive with the diagnostic drain probe. Both emitted helper
binaries compare byte-for-byte equal with `.Zi3KTT`'s combined-lifecycle
shared helpers, despite their different test addresses. **60 connected cases
pass in 4.92s**, including real stock writer returns, wake/sleep and automatic
retirement, with no helper call interception.

The separately linked recovery region uses **4410 bytes** versus 4326 for
shared validation alone. Its compiled service frame is 224 bytes versus 208;
an exercised service path uses 264 bytes versus 240. Variant-specific stack
ceilings account for this change; default variant checks remain unchanged.
The expanded standalone build is not a standalone size win: only a combined
link using ONE instance of each helper can realize cross-group saving.
No shared-body credit is claimed as installed or final fit before that link,
its actual call relocations/layout/stack checks and all integration gates.
No TT access or firmware installation occurred.

Shared bounded-flush lifecycle build (2026-08-31): opt-in
`--with-spifi-metadata-lifecycle-shared-flush` additionally selects external
TT_SHARED_FLUSH_STEP for the lifecycle and USB flush adapter. One definition
is compiled from the unchanged header body via TT_DEFINE_FLUSH_STEP and placed
at 1402e180. Link assertions require the smaller adapter to end before that
address and the shared body to end before completion decision at 1402e300.
Default header-only builds remain unchanged.

Build `.Zi3KTT` completes with ELF SHA256
`679e5c8a965a5df57d17043ef3684c4910d4fe9af06d295e311da368e68768f0`.
Candidate-region code is **9252 bytes**, saving **116 bytes** versus the
submission-only shared build and **548 bytes** versus the original 9800.
Free section capacity is **2780 bytes**; this does not include all recovery
code or imply that the task-loop glue fits. The shared regression harness
loads both actual helper bodies and all six lifecycle scenario groups pass
in **4.57s**. An initial test invocation ran before section extraction finished
and failed on the then-missing spifi-flush.bin; after the same build completed,
the rerun passed. No restart/rebuild was needed for that transient artifact.

This variant still needs repeat-build verification, cross-recovery sharing,
full integration/stack acceptance and live gates. No TT access or installation.

Shared lifecycle caller execution (2026-08-31): new
`test_metadata_lifecycle_shared.py` executes the actual combined shared-build
sections through the existing completion/cancellation-worker, retirement,
takeover/drain, OUT-status, polling and finish scenario matrices. Its loader
adds only the real 76-byte validator at 1402db50 to each harness; it does not
intercept or stub validator calls. Normal test invocation builds from source;
this run used the previously verified `.16Mliu` build via the explicit
TT_SHARED_LIFECYCLE_BUILD diagnostic override. **Six regression groups pass
in 5.10s**, including their nested case matrices.

The old completion stack equality initially failed: an exercised routed path
grew from 60 to 72 bytes with shared calls. The shared variant now has an
explicit 88+alignment-byte non-worker ceiling; initialized worker paths
retain their existing 160+alignment-byte ceiling, and original builds retain
the exact original stack assertions. These are exercised-path bounds, not
full interrupt/RTOS acceptance. The 432-byte section saving is supported by
caller execution regressions, with a measured stack tradeoff. No new image
was composed or installed, and combined recovery placement remains open.

Combined lifecycle shared-validator build (2026-08-31): new opt-in
`--with-spifi-metadata-lifecycle-shared` compiles lifecycle objects against
the external validator and places its 76-byte body at 1402db50 in the existing
accounting/task-start gap. Five lifecycle-local copies are replaced by that
one global definition; four other local copies remain in unchanged caller
groups. Default options retain the existing compilation behavior.

Two complete builds (`tt-ahb-state-probe.16Mliu` and `.cshcy8` under the task
cache) produce byte-identical ELF SHA256
`3dea4a63664d24bea79c7188d4a6f25a374d52862becd1257c380d1758f2a79c`.
The candidate region uses **9368 bytes**, down from 9800: **432 bytes saved**,
with 2664 bytes free before recovery code integration. This is measured section
space, not a claim that all recovery code now fits or that moved callers have
passed their ARM execution regressions. Those regressions and changed stack
paths still need validation before accepting the combined variant for use.

The first link caught an existing `*submission.o` wildcard consuming the new
object into the AHB section, causing a hard overlap error. Renaming the new
object to `meta_lifecycle_shared_validator.o` gives it the explicit intended
section; overlap assertions remain enabled. Both successful builds passed
the linker and script checks. No firmware packaging, installation or TT access.

Explicit shared submission validation (2026-08-31): the existing combined
ELF contains nine local `tt_submission_valid` symbols, at 10089ea2,
1402d280, 1402d854, 1402ef8c, 1402e8d0, 1402ee9c, 1402f698,
1402fea8 and 20003c5c (76 or 80 bytes each). Not all copies are in the
candidate SPIFI region; no total SRAM saving is inferred from their sum.

The header now supports opt-in external linkage through
TT_SHARED_SUBMISSION_VALID, with one definition compiled from the unchanged
function body via TT_DEFINE_SUBMISSION_VALID. Default builds retain their
prior header-only linkage. The connected shared variant resolves all its
validator calls to the single global symbol at provisional 1402e800; this
section is mutually exclusive with the standalone diagnostic drain probe.
Both repeat builds and **60 connected cases pass in 4.97s**.

Recovery-only region size is 4326 bytes, four MORE than its unshared compact
variant: it previously had only one emitted validator. This is the ABI/linkage
foundation for cross-lifecycle sharing, not an achieved capacity saving.
The production combined build still needs opt-in callers, common section
placement and behavior/stack regressions before any duplicate credit applies.
No TT access or firmware installation occurred.

Compiler-only consolidation experiments (2026-08-31): compiling all connected
recovery C sources with `-fno-inline-functions` increases compact region size
from 4322 to 5090 bytes (+768), despite reducing the service's own frame from
208 to 24 bytes. That variant was rejected for size, not accepted as a stack
or behavior improvement; its connected execution was not validated. Merely
outlining all source-level calls is not an effective fit strategy here.

The separate `-mllvm -enable-machine-outliner=always` variant remains exactly
4322 bytes with a 208-byte service frame. It is retained as a deterministic
test variant, with no claimed saving. The baseline is unchanged. Further
consolidation must explicitly share helper implementations across the existing
combined lifecycle and recovery build, rather than assume generic compiler
flags eliminate those duplicates. The additive deficit remains 2090 bytes.
No hardware accessed or firmware installed.

Probe-only drain removed from compact integration build (2026-08-31): the
standalone `tt_metadata_fault_drain_probe` is no longer unconditionally KEEP'd.
Diagnostic builds explicitly retain it with linker --undefined; compact builds
garbage-collect its entry and unused helpers. The real drain implementation
inside the task service remains. Compact tests assert the probe symbol is
absent and execute the full IRQ/writer/service/reconciliation/retirement path
with real wake/sleep code. Separate diagnostic variants still exercise the
standalone drain ABI; it is not silently dropped from test coverage.

Compact region code is **4322 bytes**, saving **876 bytes** from the 5198-byte
connected probe build. Deterministic ELF SHA256:
`e3e166d0277d97d51838c89addf9a9ad8bf36fab278ec4ceb85186469f50e1d0`.
Against the same 9800-byte combined baseline and 12032-byte region, the
additive deficit falls to **2090 bytes**, not zero. Compact and diagnostic
connected variants plus standalone ARM drain pass **189 tests in 11.30s**.
No new region, function equivalence or existing production-helper replacement
was assumed. Further verified consolidation, actual task routing and live
acceptance remain required. No TT access or firmware installation.

Actual section capacity audit (2026-08-31): `tools/audit_phase6_code_capacity.py`
reads ELF section sizes, rejects overlaps/cross-boundary sections, reports gaps
and collisions, and assigns zero unproven replacement credit. Existing combined
lifecycle ELF `tt-ahb-state-probe.UIHiKW/ahb-state.elf` SHA256
`aa9395e4223adbb87caf50431e458fa91612bdd87ec2305cf0bf850432b50a58`
uses 9800 bytes of the 12032-byte candidate 1402d100..14030000 region.
Its 2232 free bytes are fragmented, largest gap 226 bytes. Connected real-wake
recovery ELF SHA256
`d9ede6f3c81dacd832449d73c25a8442bae69d1f06a8385904d487166308062a`
adds 5198 bytes in that region, producing an additive deficit of 2966 bytes.
The current addresses collide with transmitter, observer, accounting, flush,
takeover and cancellation sections. This excludes near veneers and any future
task-loop glue. Neither ELF is thereby authorized for installation.

This is a coexistence measurement, not a lower bound after consolidation:
the isolated drain adapter and duplicated policies may be shareable or replace
existing implementations only after call/behavior equivalence is verified.
Next combined-placement work must explicitly identify those substitutions,
measure shared-code builds, or establish another executable region. Merely
reassigning addresses cannot fit the additive build. Capacity arithmetic and
invalid-region rejection have three targeted tests. No hardware accessed.

Unified recovery task turn (2026-08-31): `tt_out_fault_task_turn` now joins
the service and final-retirement entries. Pending returns 0 after the real
timed sleep; drained/reconciled work proceeds directly to fresh retirement
checks, returning 3 only after release; no-fault returns 2; rejection retains
failure and returns -1. This is a single task-turn API, not yet the stock
task-loop patch. Its isolated code is reserved at 1402ff80 with a 128-byte
linker ceiling, independently of the retirement section.

The whole-handler fixture exercises both explicit-stage and unified-turn
variants across both stock wrappers, wake implementations and service fault
cases. Automatic success archives the diagnostic/receipt, clears only the
failed transfer and preserves newer queued SETUP; the next call returns
no-fault without further sleep or MMIO. **120 connected tests pass in 7.31s**.
The instrumented unified-turn path stays within its 264-byte observed stack
ceiling; production exception/caller bounds remain separate obligations.

The owning task loop still must branch on these results: retry via another
turn after 0, stop normal dispatch on -1, and use owned queue claiming after
3 rather than resume the stale stock selector. No implicit event consumption,
host-triggered proof flag, actual loop patch or firmware installation is
established by this test. Combined placement and live Phase 6 gates remain.

Connected ARM final retirement (2026-08-31): `metadata_fault_retire_arm.c`
binds the retirement policy to fixed state, with archive 2000d57c..2000d5a8
and isolated entry 1402f300. The task adapter rejects nonprivileged/handler,
masked, wrong-task, epoch and active-cancellation conditions. Under the same
guard it checks fresh SETUP/PRIME/FLUSH/STATUS/COMPLETE/SETUP before retirement;
nonzero stock writers or absent integrated producer exclusion veto release.
No MMIO writes or sleep occur in this adapter. All archive/code addresses
remain provisional until combined image reservation.

The full-handler fixture now continues successful drain/reconciliation into
actual ARM retirement. Before success, seven changed controller/task states
plus mask/exclusion rejection preserve all lifecycle state. Success archives
the original diagnostic plus receipt, releases both slots and FAILED lease,
preserves global serials and the newer SETUP, and makes the service return
no-fault. Retirement replay rejects without mutation. Freestanding memcpy
and memcpy4 share the byte-wise implementation, avoiding an unresolved ABI
dependency. **85 connected/native tests pass in 6.76s**.

This establishes same-instance software transition execution, not production
recovery: the fixture still schedules each service/retirement turn explicitly,
supplies producer exclusion, and models controller W1C/flush. Production
task-loop branches and event dispatch, all producer hooks, combined layout,
retirement-stack audit and live normal/audio/recovery acceptance remain open.
No TT access or firmware installation occurred.

Final fault-retirement policy (2026-08-31): `tt-metadata-fault-retire.h`
implements software retirement after verified drain/reconciliation and a
caller-held fresh quiescence/exclusion gate. It validates matching lease,
submission/drain/observer owners, optional captured-status ownership,
publication generation/disarmed state, cleared bindings, receipt epoch and
remaining event ordering. Failed-epoch transfer events still in the queue
veto retirement. All fallible checks precede mutation.

Success archives the latest fault diagnostic and reconciliation receipt,
zeros both submission slots and transfer-local status/observers/OUT owner,
clears fault/drain/receipt scratch for reuse, clears sticky submission/event
failure and releases the stock-exclusion lease last. Global event/submission
serials, publication generation, and surviving queue/active events remain.
This is a latest-fault archive, not an append-only history; host evidence
capture remains a separate obligation. Repeated retirement rejects.

Thirteen native scenarios cover success and wrong epoch/owner/binding,
unremoved failed event, incomplete drain, armed publication, wrong receipt,
status/observer conflicts, malformed active event and absent quiescence.
Failures preserve the entire test state; success preserves the newer SETUP
and copies diagnostic evidence. Retirement/reconciliation/event suites pass
**3 tests in 0.60s** with UBSan.

Not yet ARM-bound or installed: archive placement, fresh controller admission
immediately before retirement, producer exclusion, actual task-loop routing,
full combined layout/stack audit and live recovery remain required. The
native quiescence flag is a fixture prerequisite, not a hardware proof.

Recovery-service stack evidence (2026-08-31): both deterministic ARM builds
now retain compiler stack-usage records. `tt_out_fault_task_service` has a
208-byte static frame including its private reconciliation snapshot;
`__aeabi_memcpy4` is frameless. Every frame in this compilation unit is
reported static. Connected service execution tracks SP at every instruction:
observed maximum descent is 240 bytes in tested containment/drain/cleanup
paths, 224 on writer-pending plus real stock sleep, and 208 on early rejection.
Assertions pin the compiled service frame and cap the observed descent at
240 bytes. **84 connected cases pass in 5.77s** before adding the frame-pin
assertions; these numbers describe this compiler/build and exercised paths.

Against the USB task's 768-byte allocation, the pinned stock 64-byte frame
plus observed service descent totals 304 bytes, leaving 464 bytes arithmetically.
That is NOT a complete stack bound: the production call bridge, exception
stacking/nesting and unexercised callee paths must be included, and the fixture
uses a synthetic service SP so that modeled preemption does not overwrite
the suspended writer's frame. No claim of live stack acceptance is made.
This evidence does not justify using existing task stacks as spare storage.

Connected task drain-to-reconciliation (2026-08-31): the ARM service now calls
`tt_metadata_fault_reconcile` immediately after both drains report DONE,
under the same guard. The controller adapter admits only fixed SETUP, PRIME,
FLUSH, STATUS and COMPLETE reads. A provisional 16-byte receipt at
2000d56c..2000d57c records the one-time event cleanup; re-entry with a receipt
rejects before further containment or drain work. Service result 1 now means
drained AND events reconciled, never ownership release or USB recovery.

The second argument is explicit integrated-producer exclusion, not a host
permission flag or something inferred from idle controller reads. Fixtures
provide it; the production proof and all producer hooks remain requirements.
The freestanding build includes the compiler-required memcpy4 implementation
for private queue snapshots instead of leaving a hidden libc dependency.

Whole-handler RX/TX cases now contain an active failed-epoch IN event, queued
failed OUT and a newer SETUP. Real ARM reconciliation removes the first two,
preserves the newer SETUP/serial and sticky failure, clears only their event
bindings, and records the receipt. Missing exclusion, conflicting binding,
new SETUP, pending IN completion and expiry preserve events/bindings/receipt.
Replay rejects without MMIO or sleep. **84 connected tests pass in 5.64s**.
Scheduling and controller behavior remain modeled; combined state placement,
full stack acceptance, final retirement and production loop are outstanding.
No TT access or installed firmware change; Phase 6 remains incomplete.

Pending recovery uses real timed sleep (2026-08-31): task service now restores
the incoming interrupt mask before calling stock `100168ac` with argument 1
only when returning pending. This is the already pinned timed-sleep ABI, not
the binary event wait. The connected whole-IRQ/writer fixture executes the
actual sleep body, mask helpers, current-task lookup, clock read and PendSV
request helper, with no sleep spy. For USB task slot 3 at tick 100, the stock
code writes wait selector fffffffe and deadline 101, clears READY bit 2, and
returns with stack/mask preserved. Both writer-pending and drain-pending turns
sleep; bad task/mask/epoch, deadline failure and drain completion do not.
Connected IRQ tests pass **68 tests in 5.53s**. Controller, preemption and
subsequent task-turn invocation remain modeled; no live device access.

The concrete remaining scheduling change is the owning loop branch: after
pending sleep returns, it must re-enter fault service rather than dispatch
the old selector or wait on the stock semaphore. Production hook placement,
full event/mailbox ownership, final recovery and image composition remain
open. A stopped system tick can still prevent timed sleep from completing;
these tests do not establish a watchdog or real exception delivery.

Bounded task-side fault service (2026-08-31): `tt_out_fault_task_service`
now connects existing guarded containment, one-time drain initialization and
one bounded drain step in the connected ARM build. It requires privileged
unmasked USB-task execution, no BASEPRI/FAULTMASK restriction and the exact
current epoch. A tracked writer returns pending without controller writes or
drain initialization. After writer exit, containment issues any deferred OUT
FLUSH/ACK, drain adopts that attempt, and the IN flush is issued. Subsequent
turns preserve the original deadline/budget. Return 1 means drained, NOT
recovered; 0 pending, -1 rejected/failed, 2 no latched fault with no sticky
failure. Failure flags and descriptor ownership are not released.

The whole-handler fixture now invokes this service before and after actual
patched writer-return execution, replacing manual containment/initialization
calls. RX/TX and real/spied wake variants cover success, wrong task, incoming
mask, replacement epoch and deadline expiry. USBSTS/ENDPTCOMPLETE W1C and
FLUSH write-one bit accumulation remain explicit controller models. Connected
IRQ, containment, ARM drain and native reconciliation suites pass **79 tests
in 6.28s**. No hardware accessed.

Production task-loop invocation and rescheduling remain unimplemented: pending
must not enter an indefinite event wait or tight polling loop. In particular,
an early task turn with an active writer requires a later turn after exit.
Final recovery/reconciliation, combined image placement and live gates remain.
This implementation is kept in the connected integration fixture, not installed
firmware; the no-fault return is not authorization to bypass normal dispatch.

Whole stock IRQ and writer-return execution (2026-08-31): the connected ARM
fixture now additionally executes stock entry 10012028 through its real exit,
the stock mask helpers, both patched wrapper admissions and both patched
returns. Four cases cover RX/TX wrappers with real/spied wake. All **52 tests
pass in 5.44s**. Admission increments the writer count; the full IRQ rejects an
injected CUSTOM/writer inconsistency, retains OUT completion without FLUSH/ACK,
and returns with stack/mask restored. The actual patched epilogue decrements
the count to zero. Explicitly invoked deferred containment then issues exactly
one FLUSH and OUT acknowledgement without repeating wake.

This resolves a narrower scheduling question: stock 10012092 acknowledges
USBSTS.UI BEFORE the custom OUT route. NXP UM10430 Rev3.1 sections 23.6.4.1 and
23.6.5.1 describe USBSTS/UI and its enable as the interrupt source, separately
from ENDPTCOMPLETE. With independently modeled W1C registers and no fresh
transaction, the full handler returns with USBSTS.UI clear and OUT completion
still set. A retained OUT bit alone is therefore not evidence of an interrupt
storm, NOR a promise of another IRQ to finish containment.

The next production requirement is explicit deferred task service, not reliance
on a repeated OUT IRQ. The fixture deliberately injects the inconsistent lease,
models preemption and service, and skips the stock descriptor-work body between
admission and epilogue. It does not prove scheduler progress, asynchronous
hardware behavior, or recovery completion. No TT access or installation.

Stock-writer exclusion correction (2026-08-31): the dispatcher rejected an
active tracked stock writer, but its error route still called containment,
which could issue FLUSH/ACK against that writer. Containment now accepts the
writer count sampled under the caller's common guard. Nonzero counts (including
the sticky UINT32_MAX sentinel) retain FAILED state, the first diagnostic and
owners, but defer both controller writes and leave flush_attempted zero.
The initial wake is still attempted once. A later call with count zero issues
the first FLUSH and acknowledges only observed OUT completion; it does not
overwrite first-failure evidence or issue another wake. A deferred call returns
false, not successful containment or quiescence.

Native tests exercise deferral, repeated deferral and modeled writer exit.
Connected ARM tests execute the actual route/containment with both wake variants
and incoming interrupt masks, retaining the pending OUT bit until modeled exit.
Containment, connected IRQ, ARM drain and native reconciliation/events/drain
suites pass **61 tests in 5.04s**. No hardware accessed or image installed.

Production integration must arrange deferred service after the admitted writer
exits. Leaving a completion pending can retrigger IRQs; eventual writer/task
progress and bounded interrupt behavior are NOT established by these tests.
The drain correctly refuses to start before flush_attempted becomes one.
Actual writer-return scheduling, recovery completion, combined placement and
live acceptance remain open; this correction alone is not a flashable candidate.

Drain-to-event reconciliation admission (2026-08-31):
`tt-metadata-fault-reconcile.h` connects the existing drain and event policies.
It requires both drain directions DONE/issued with matching saved owners and
FAILED lease, then performs fresh bounded controller-idle/SETUP/epoch checks
before removing failed-request events. Pending OUT or IN completion bits,
busy endpoints, replacement SETUP, changed owner/epoch, stock writers or absent
producer exclusion reject reconciliation. The bridge issues no MMIO writes.

Ten same-state native scenarios initialize/step the real drain policy to DONE,
then attempt reconciliation. They verify rejected event/binding preservation,
unchanged DMA owners, and preservation of the next queued SETUP on success.
Reconciliation/events/drain/containment suites pass **4 tests in 0.72s**, with
UBSan. Producer exclusion and controller behavior remain modeled; failure
flags stay set and no descriptor owner is released. ARM binding, final recovery
completion and actual task scheduling remain pending. No device accessed;
Phase 6 remains incomplete.

Failed-event reconciliation policy (2026-08-31):
`tt-metadata-fault-events.h` validates the active record and bounded live ring
in serial order, then removes only SETUP/OUT/IN events for the failed epoch.
Newer work and unrelated event codes are retained in order, including across
ring wrap. Nonzero completion bindings must resolve to matching removed
directional events; missing or conflicting bindings reject without mutation.
A private receipt records epoch, removal count, consumed active serial and
the preserved event high-water. Repeated reconciliation rejects a used receipt.

Sixty-four native cases cover all eight ring heads and malformed/duplicate
records, missing/wrong bindings, absent prerequisite, and replay. Assertions
verify rejected-state equality and preserved queue order/head/serial/failure
flag. Event reconciliation, drain and containment suites pass
**3 tests in 0.58s**, with UBSan. The helper requires independently completed
flush and pending-bit handling under the common guard; tests supply that proof.
It intentionally does not clear failure flags, release owners or resume USB.
Production reconciliation admission, recovery completion, ARM placement and
task scheduling remain outstanding. No device accessed; Phase 6 incomplete.

Same-instance IRQ-to-task drain execution (2026-08-31): the connected ARM
fixture now links the deferred task adapter alongside stock routing,
attribution, publication, acknowledgement, wake and containment. Queue-full
and wake-failure cases continue in the same emulator using the exact fault,
owner and event records produced by containment. The task initializes once,
rejects replay, observes the prior OUT flush and issues only the required IN
flush before reporting both directions DONE. Failed queue/owners and the
first diagnostic record remain byte-identical across drain verification.

Connected IRQ and isolated drain ARM suites pass **57 tests in 3.99s**.
The test explicitly models task scheduling and hardware clearing FLUSH;
particularly, manual scheduling after wake failure does not prove production
recovery. No failed-event reconciliation or ownership release is performed.
All new IRQ/drain addresses remain isolated harness placement; production
scheduling, combined placement and live validation are still required.
No device accessed; Phase 6 remains incomplete.

ARM deferred-drain adapter (2026-08-31): `metadata_fault_drain_arm.c` builds
deterministically to 876 bytes. The task entry checks privileged thread mode,
BASEPRI/FAULTMASK, incoming mask, fixed context, current USB task, stock writers
and epoch. Begin adopts the diagnostic OUT attempt once with a fixed 10-tick/
four-step cleanup budget; step uses only the fixed flush/active/prime reads and
selected OUT/IN flush writes. Provisional state is 2000d51c..2000d56c.

Nine ARM cases exercise admission rejection, initialization replay rejection,
first IN flush without duplicate initial OUT flush, pending flush, active OUT
retry, timeout and owner replacement. Successful subsequent observation returns
DONE while preserving FAILED lease and both owner slots. Memory hooks reject
all non-stack writes outside drain state and selected ENDPTFLUSH writes.
ARM/native drain suites: **10 passed in 0.44s**. This remains isolated code
placement with modeled DMA; fault-event reconciliation, actual task scheduling,
combined state/code reservation and recovery acceptance are still pending.
No device accessed; Phase 6 remains incomplete.

Deferred containment flush verification (2026-08-31):
`tt-metadata-fault-drain.h` adopts the IRQ's one attempted OUT flush and starts
a separately bounded task-side cleanup budget once, also flushing IN. It
snapshots both existing owner identities without clearing sticky failure state.
Each step uses the existing bounded NXP flush implementation for both
directions; identity/epoch replacement, reactivation, timeout or exhausted
observation budget fails closed. Reinitialization cannot extend the budget.

Eight native scenarios cover idle completion, still-pending flush, status-busy
retry, timeout, owner/epoch replacement, reactivation and exhausted attempts.
They verify no duplicate initial OUT flush, one initial IN flush, fixed start
ticks and unchanged owners. Drain plus containment suites pass
**2 tests in 0.34s**, with UBSan. DONE only reports this flush observation:
pending completions, failed event reconciliation and actual owner release
remain separate. The cleanup budget begins at task admission, not the IRQ
timestamp; no end-to-end recovery latency bound is claimed. Orphaned/malformed
ownership rejects admission and still needs an explicit recovery path.
No ARM adapter/placement or task scheduling yet; no device accessed.

Connected ARM containment (2026-08-31): the connected route now calls the
real guarded `tt_out_irq_contain` adapter, not a containment spy. It uses
provisional fault storage at 2000d500..2000d51c, preserves existing owners,
blocks stock admission with FAILED takeover, initiates the selected OUT flush,
and acknowledges observed OUT bits. Its separate write adapter adds only
ENDPTFLUSH bit 0; the publication adapter still cannot issue flush commands.

Connected IRQ plus native containment suites pass **49 tests in 3.55s**.
All failure scenarios re-enter the actual stock route with another pending
OUT bit and verify acknowledgement without another flush/wake or any change
to the first diagnostic record. The real-wake variant now has no substituted
custom dispatcher, attribution, wake or containment callee; W1C/DMA behavior
and producer exclusion remain modeled. The legacy callback remains a spy.

This is containment execution, not recovery acceptance: deferred task cleanup
must observe flush/status and handle failure flags without losing queued work.
Fault-state reservation and all new IRQ code/veneer placement remain outside
the combined image. No image installed or device accessed; Phase 6 incomplete.

Bounded containment policy (2026-08-31): `tt-metadata-out-contain.h` latches
the failed OUT owner and first completion snapshot, sets takeover/submission/
event failure before I/O, attempts one OUT-only FLUSH, acknowledges only an
observed OUT completion bit and attempts one wake. It retains all submission
owners, bindings, original-status storage and queue contents. Re-entry may
acknowledge a newly observed OUT bit but never reissues FLUSH/wake or overwrites
first-failure evidence. The private fault record is 28 bytes and has no assigned
production address yet. Per-operation failures remain sticky in that record.

Ten native cases cross inherited mask and read/flush/ack/wake failures, each
followed by re-entry. Assertions cover preservation, selected-only writes,
ordering and mask restoration. Containment plus IRQ/dispatcher suites pass
**2 tests in 0.43s**, with UBSan. No new hardware commands were sent.

NXP UM10430 section 23.10.11.5 explicitly requires observing flush completion
and checking endpoint status, and discourages that wait in the ISR. This policy
only initiates containment; it does NOT prove quiescence or safe reuse. Deferred
cleanup must handle the latched flush attempt and possibly retry within its
own fixed deadline. Wake failure leaves diagnostic state, not a working recovery
path. ARM binding, task consumption, fault-record placement, and live behavior
remain pending; Phase 6 is incomplete.

Connected attribution checks (2026-08-31): the connected ARM IRQ fixture now
links `metadata_out_attribution_arm.c` instead of the proof spy. It verifies
guarded privileged entry, CUSTOM lease/epoch, no tracked stock writer, saved
pre-prime OUT identity, matching ARMED slot and observer, valid observer timeout/
result, and unchanged fixed dTD/QH base configuration. It does not chase a
hardware-modified queue-head pointer or require successful dTD status before
publishing error work. All reads use fixed addresses.

The connected route/dispatcher tests cross both wake variants and incoming
masks with twelve scenarios, including corrupt descriptor/QH bases, mismatched
observer/owner and invalid timeout. **48 passed in 3.29s**. The attribution
routine executes real ARM instructions; only its entry is observed for trace
ordering. The real-wake variant retains only containment as a function spy.

Attribution remains conditional on a global invariant: CUSTOM can only be
established by validated takeover/prime, and every producer must honor that
lease until retirement. Consistent RAM cannot prove that invariant alone.
Fixture-owned producer exclusion is not production installation evidence.
Failure containment, full producer wiring, combined placement and task dispatch
remain incomplete. No device accessed; Phase 6 remains incomplete.

Connected real wake (2026-08-31): the stock-route/ARM-dispatch test now has
a second deterministic link using the existing `reader_event_pump_arm_probe.c`
guarded signal adapter, with unused sections removed. That adapter runs its
task-list preflight and the actual hash-pinned stock signal and mask/head/
PendSV helpers. The wake call is observed, not substituted, in this variant.

Both variants pass **32 tests in 2.54s**. Real-wake success and queue-overflow
notification set the binary latch; an unaligned task-list head causes
preflight rejection, retains the latch and reaches containment. The actual
route still restores the incoming interrupt mask. Attribution and containment
remain explicit spies; the real-wake test list is fixture-owned and stable.
This closes the connected wake-spy gap, not live scheduler/IRQ timing or
production failure handling. Code addresses remain isolated harness placement.
No device accessed; Phase 6 remains incomplete.

Real ARM dispatcher behind stock routing (2026-08-31):
`metadata_out_irq_dispatch_arm.c` binds lifecycle records and controller reads/
writes to fixed addresses. It requires privileged guarded entry, asks the
external attribution provider about the saved pre-prime OUT identity, and
calls the actual dispatch/publication/ack/wake policy. Only ENDPTCOMPLETE and
the original OUT dTD token are readable through its I/O adapter; the only
permitted write is W1C bit 0 at ENDPTCOMPLETE.

`test_metadata_out_irq_dispatch_arm.py` links this 832-byte deterministic ARM
dispatcher behind the assembly route and executes the actual pinned stock
continuation. Sixteen cases cover two masks and successful, legacy, denied
proof, active writer, orphaned ownership, full queue, wake failure and error
status paths. They verify the route actually captures/publishes/acknowledges,
not a dispatcher spy, and that no custom path falls back to stock OUT handling.
**16 passed in 1.31s**. W1C behavior is modeled; attribution, wake and containment
remain explicit function spies. New code/veneer addresses remain isolated
harness placement, not combined-image allocation. No hardware accessed;
Phase 6 remains incomplete.

OUT dispatcher admission (2026-08-31): `tt-metadata-out-dispatch.h` now
distinguishes clean stock ownership, eligible custom ownership and inconsistent
state. Legacy requires no custom owners, bindings, capture or observer residue.
Custom processing requires the CUSTOM lease, the saved pre-prime OUT token,
matching ARMED slot/observer, no stock writer and exact independent attribution.
Other states return the assembly route's ERROR value, never legacy fallback.
The dispatcher explicitly translates IRQ ERROR/NONE/POSTED into route
ERROR/OWNED/OWNED; NONE must not run the stock acknowledgement from its older
completion snapshot.

Ten native admission cases exercise clean legacy, real owned capture/publish/
ack/wake, transitional/orphaned/stale/failed states and pending-bit disappearance.
They assert no I/O on admission rejection, and no ack/wake for owned NONE.
Native IRQ/dispatcher and assembly routing regression suites pass
**17 tests in 1.09s**. The assembly still uses its dispatcher spy: the new policy
has not yet been linked as that callee. Fixed-address bindings, attribution
provenance and production failure containment remain required. No hardware
accessed; Phase 6 remains incomplete.

Stock OUT IRQ routing boundary (2026-08-31): the pinned instructions at
100120d4 are `ldr r2,[pc,#22c]; ldr r3,[r2,#40]` (8b4a136c).
The experimental route replaces those four bytes with a branch via a near
veneer. Legacy dispatch reconstructs both overwritten loads and resumes at
100120d8; owned dispatch resumes at 100120ec, bypassing the OUT callback and
its unconditional W1C at 100120e8. Unknown/error results invoke a separate
mandatory containment routine before the same continuation. The original
saved completion snapshot remains available to the following IN branch.

`test_metadata_out_irq_route.py` executes the pinned stock block plus the new
route in 16 combinations of decision, incoming mask and stack alignment.
It verifies legacy OUT callback/ack, owned OUT bypass, mandatory error
containment call, and unchanged subsequent IN callback/ack. Guard and stack
are restored; custom calls receive an aligned stack and held guard.
**16 tests passed in 0.89s**. Dispatcher/containment and callback bodies remain
explicit spies. Audio branches beyond this block are not executed by this test.

The near veneer at 10001040 and route at 1402d100 are isolated harness
addresses, not combined-image placement. Dispatcher ownership admission and
failure containment are not implemented by this route, so it must not be
flashed. No device accessed; Phase 6 remains incomplete.

Stock wake execution evidence (2026-08-31):
`test_stock_signal_execution.py` runs hash-pinned stock 100165ce and its real
mask, task-head and PendSV-request helpers, with no signal spies. Twenty-four
cases cross mask 0/1, thread/handler IPSR, latch count 0/1 and no/first/last
waiter in a stable 16-node task list. It verifies clearing only the matched
wait object, setting READY, the exact PendSV write, saturating the binary
latch when no waiter exists, return zero and restoration of mask/stack.
Stock wake/mask regression suites pass **46 tests in 0.27s**.

This supports using the existing `tt_probe_event_signal_internal` adapter,
which validates the task list and retains exclusion through stock traversal,
instead of introducing another semaphore. The list here is fixture-owned;
handler-mode execution is emulated, PendSV is only observed as a request,
and scheduler service, exception overhead and live latency remain unproven.
Production OUT IRQ binding and failure containment still need implementation.
No device accessed; Phase 6 remains incomplete.

Owned OUT IRQ orchestration (2026-08-31): `tt-metadata-out-irq.h` adds the
bounded capture/publish/ack/wake order through trusted callbacks. Under one
guard it reads ENDPTCOMPLETE, captures the original OUT dTD token at 2000d004,
publishes identity-bound code-2 work, then W1C-writes only bit 0. It restores
the inherited guard before signaling. No pending OUT bit means no publication,
acknowledgement or wake. Read/publication/ack/wake failures retain ownership
and latch sticky failure where processing has begun. Error status still
publishes cancellation work rather than masquerading as successful data.

Twenty native cases cross inherited mask 0/1 with ten success/admission/I/O/
queue/error-status conditions. The write callback asserts publication and
original capture precede acknowledgement, unrelated completion bits survive,
and the wake callback asserts mask restoration. IRQ/publication/handoff/cleanup
suites pass **4 tests in 0.88s**, with UBSan. This remains modeled I/O, not the
actual stock interrupt handler replacement.

ERROR requires caller quarantine/cancellation, not repeated polling/re-entry
on a retained pending bit. An acknowledgement failure or queue overflow can
leave that bit pending; without the production failure route this helper must
not be installed as a complete IRQ handler. IRQ-safe wake, independent
attribution, combined ARM placement and task dispatch remain outstanding.
No device accessed; Phase 6 remains incomplete.

ARM OUT-completion publisher (2026-08-31): the fixed-address adapter
`metadata_out_completion_arm_probe.c` builds deterministically to 392 bytes.
Fifteen ARM cases verify guarded publication, privilege/proof/identity
rejection, occupied capture/binding, queue overflow and error status retention.
Writes are limited to owned software records; IN owner and active IN event
remain unchanged. ARM and native publication/handoff/cleanup suites pass
**18 tests in 0.91s**. The isolated address overlaps combined code and must not
be flashed. Combined placement, original-status attribution, acknowledgement
and task wake remain required in the owned IRQ path. No device accessed.

Combined cleanup placement (2026-08-31): compiling only the cleanup adapter
with function sections and inlining disabled permits four explicitly bounded
groups in existing gaps: core 308 bytes at 1402d2cc, entry/status checks
248 bytes at 1402e508, completion resolution 236 bytes at 1402ef10, and
controller/helper code 276 bytes at 1402f7ec. Total 1068 bytes versus 794 in
the isolated inlined build. No existing code section was moved. Assertions
protect every preceding/following section; the unused OUT-poll utility section
must remain empty where it shares the resolver address. Twelve zero-initialized
OUT original-status bytes are now linker-reserved at 2000d4f4..2000d500.

The combined deterministic suite verifies exact sections, all baseline bytes,
no overlaps/undefined symbols/relocations, and executes all 25 cleanup cases
on these actual split linked bytes. **10 tests passed in 94.61s**, including
the other combined lifecycle regressions. Initial execution failed from the
user's /tmp quota, not a placement assertion; the build script now honors
TMPDIR and verification ran under
`/home/jmainguy/.cache/tt-finish-build.uXpQ9s`. Existing evidence was preserved.

This closes cleanup's combined code/state placement gap, not production
integration. The status-publication/handoff adapters, IRQ/task dispatch,
attribution/terminal harness replacements and recoverable installable-image
composition remain outstanding. No device accessed; Phase 6 is incomplete.

ARM successful-cleanup adapter (2026-08-31):
`metadata_transfer_finish_arm_probe.c` builds deterministically to **794 bytes**.
It checks fixed context, privileged thread mode, BASEPRI/FAULTMASK, incoming
PRIMASK, current USB task, saved OUT identity, tracked stock writers and all
36 cancellation-attempt bytes. Controller-idle reads and cleanup share one
interrupt guard; caller mask is restored. Saved event/IN/OUT identities remain
caller arguments; the adapter does not reacquire them from current active work.

Twenty-five ARM emulator cases cover success, rejected callers/identities,
failed status, cancellation, SETUP and both EP0 directions of PRIME/FLUSH/
STATUS/COMPLETE. A write hook permits only bounded stack and intended cleanup
records, requires masked lifecycle writes, and rejects MMIO writes. Rejected
cases produce no lifecycle writes. Success retains queued next work, serial
counters and publication high-water. ARM plus native cleanup/handoff/OUT
publication suites pass **28 tests in 0.99s**.

This remains isolated: its test address 1402d100 overlaps existing combined
code and must NOT be installed. OUT status storage at 2000d4f4 is provisional,
not yet linker-reserved. Combined placement, status capture/publication and
handoff adapters, production task/IRQ integration, independently established
exclusion/attribution and live validation remain outstanding. The proof argument
is not a host permission flag. No device accessed; Phase 6 is incomplete.

Controller-idle cleanup veto (2026-08-31):
`tt-metadata-finish-controller.h` performs at most six reads: SETUPSTAT,
ENDPTPRIME, ENDPTFLUSH, ENDPTSTATUS, ENDPTCOMPLETE, then SETUPSTAT again.
Either EP0 direction's busy/pending bit rejects cleanup; unrelated endpoint
bits are ignored without acknowledgement. Epoch mismatch, non-exact producer
exclusion, tracked stock writers or active cancellation reject admission.
It requires the shared guard and exclusive ownership to remain held through
the following cleanup; the result must not be cached across scheduling.

The same-state native lifecycle test now crosses 15 controller/software
admission conditions with 15 cleanup conditions (225 cases). It exercises each
direction of all four controller registers, SETUP before/after observation,
epoch replacement during observation, producer exclusion, stock writers and
active cancellation. Every rejected combination retains lifecycle state;
successful cleanup tolerates unrelated audio endpoint bits. No write callback
is supplied, and read order/count are asserted. Cleanup/handoff/publication
suites pass **3 tests in 0.70s** with UBSan.

These reads are a hardware-state veto, not proof of descriptor attribution or
software exclusion. Callbacks remain a native model: the fixed-address ARM
adapter and production IRQ/task wiring are still needed, as is physical
verification. No device accessed; Phase 6 remains incomplete.

Successful-transfer cleanup follow-up (2026-08-31):
`tt-metadata-transfer-finish.h` validates the claimed/bound OUT completion,
both saved DONE owners, successful original IN/OUT status, matching observers,
the consumed publication generation and CUSTOM lease epoch. Failed/cancelled
observers reject successful cleanup. It requires exact external permission for
both-direction quiescence, pending-bit handling, producer exclusion and no
active cancellation work. It does not acquire that evidence itself.

After validation, under the caller's common guard, it clears both descriptor
owners, the active OUT event/binding, private status/observer records and saved
OUT owner, then clears the takeover lease last. It preserves submission/event
serial counters, queued events, publication high-water and unrelated state.
Fifteen native cases include the full IN publication/claim, OUT arm, IN event
handoff, OUT publication/claim and successful cleanup chain, plus rejected
identity/status/phase/epoch/observer/proof cases. Rejections leave the tested
state byte-identical. Success preserves a queued next SETUP and allows a fresh
takeover reservation and monotonically increasing submission serial.

Cleanup, handoff, OUT publication, OUT submission and original-status native
suites: **5 passed in 1.14s**, with UBSan. These are software lifecycle tests;
the next reservation test does not claim a second hardware transfer. No new
ARM placement, production task/IRQ hookup, hardware quiescence provider,
installation or live execution is established. Cancellation cleanup remains a
distinct path. Phase 6 is incomplete; no device accessed.

IN-to-OUT event handoff follow-up (2026-08-31):
`tt-metadata-status-handoff.h` resolves the exact claimed IN event against its
binding and saved owner, requires successful original IN status, the CUSTOM
lease/current epoch, and the exact later OUT owner in ARMED or DONE state.
Under the caller's common guard it consumes only the IN event and clears its
event binding. Both submission slots, both status records and the takeover
lease remain held. This is software event retirement, not DMA retirement.

The native same-state test runs 18 cases: OUT publication before or after
handoff, each with success or eight identity/status/lease/phase/binding/epoch
faults. Success allows the queued OUT event to be claimed and resolved to its
original serial. Rejections preserve submissions, events and bindings; successful
handoff preserves queued records and serial counters. Handoff, OUT publication
and original-status native suites pass **3 tests in 0.56s** with UBSan.

Production must call this only after the exact OUT status stage is admitted,
and retain saved identities across task scheduling. No ARM adapter, IRQ hook,
final both-direction cleanup or hardware validation is supplied by this helper.
The successful OUT event still holds ownership pending final cleanup. No
device accessed; Phase 6 remains incomplete.

OUT completion publication follow-up (2026-08-31): shared original-status
capture now accepts an explicit direction; the existing IN wrapper retains its
signature. `tt-metadata-out-completion.h` captures an independently attributed
OUT token and publishes code-2 work bound to the saved submission identity.
It requires the CUSTOM lease and matching lease epoch, a vacant OUT binding,
an ARMED exact owner and an empty capture record. Error status is published
for cancellation rather than discarded. Queue overflow retains captured status
and DONE ownership and latches the existing submission/event failure flags.
It performs no MMIO, acknowledgement, wake, descriptor reuse or lease release.

Native tests cover twelve admission/error/overflow cases, including successful
claim/resolution and duplicate rejection. The capture regression/ARM suite
passes 65 tests in 0.74s. Combined deterministic lifecycle and new publication
tests pass 10 tests in 76.71s, preserving all previous expected ARM section
sizes and baseline bytes. The new publication helper is not yet an installed
ARM IRQ entry and its attribution argument remains an external obligation.

The next handoff must consume the claimed IN completion event without releasing
its DONE descriptor owner: `tt_events_claim` cannot claim OUT while IN remains
active. Only after independently attributed OUT completion and both-direction
quiescence may final cleanup release both owners and clear the takeover lease.
This event handoff and final cleanup are not implemented by publication alone.
No hardware accessed; Phase 6 remains incomplete.

2026-08-31 guarded polling integration: the ARM OUT follow-up entry now builds
and executes in the combined lifecycle candidate. Its 320-byte core occupies
1402d8a0..1402d9e0 and its 124-byte guarded entry occupies
1402ea20..1402ea9c. No additional utility code is emitted. Link assertions
protect the neighboring transmitter, accounting and cancellation code;
deterministic combined builds preserve every baseline extracted binary.

The combined test executes OUT submission followed by polling in the same
emulator memory state, using the observer and serial created by submission,
not a reconstructed intermediate fixture. Six continuations cover ACTIVE,
fast COMPLETION, timeout, replacement SETUP, changed epoch and exhausted
observation budget. Polling writes only the observer, retains the original
deadline and both submission identities, and never primes again. Nine separate
poll-entry cases also check admission and mask restoration.

Verification: `test_metadata_lifecycle_combined.py`,
`test_metadata_out_poll_arm.py`, and `test_metadata_out_status_arm.py`:
**27 passed in 75.16 seconds**. An initial combined link failed because the new
sections were declared after higher-address sections; declaring them in their
address positions fixed the ELF file-range overlap without changing addresses
or weakening bounds. This remains offline evidence, not a flashed image.

Next production obligations: route phase-4 status submission and bounded polls
from the USB task; attribute OUT completion and finish/clear the complete owned
transfer; replace attribution and cancellation-terminal harness bindings;
connect interrupt/task dispatch without the stock competing acknowledgement
path; compose and validate a recoverable installable image. An ACTIVE or
COMPLETION observer result is historical observation, not permission to release
ownership. Phase 6 remains incomplete. No hardware accessed in this check.

Persistent-prime-observer follow-up: the shared observer now has explicit
direction-taking helpers, with existing IN entry points wrapping direction 1.
OUT status initializes a separate observer before PRIME and performs the first
direction-0 observation through that same bounded logic. The observer retains
the original start tick, timeout and four-observation budget; write failure
latches FAILED. No observation releases an owner or issues another prime.

Native follow-up tests drive WAIT to ACTIVE, fast COMPLETION, deadline failure
and observation-budget failure while verifying unchanged write/prime counts,
retained OUT ownership and unchanged deadline. These calls are not yet scheduled
on the device. The ARM OUT submission now allocates/initializes the 24-byte
observer at 2000d4dc..2000d4f4; code grows to 1328 bytes, ending at 1402ff30,
leaving 208 bytes at the end of this flash window. There are separate layout
gaps, but no new placement is authorized merely by this arithmetic.

Combined deterministic layout/execution and native OUT-status suites pass
nine pytest tests in 72.67s. Baseline section equality also passes after the
shared-observer refactor, preserving existing IN binary outputs. The separate
guarded ARM follow-up entry and scheduler connection are still pending. No
device, SD, flash or live audio access occurred.

ARM integration follow-up: `metadata_out_status_arm_probe.c` supplies a
fixed-context task entry taking the saved IN serial/epoch and exact trusted
OUT-quiescence permission. It rejects non-task/unprivileged execution,
nonzero BASEPRI/FAULTMASK or incoming PRIMASK, wrong USB task and tracked stock
writers. Its bounded I/O permits only audited reads, eight fixed OUT dTD
writes, OUT QH link/token writes and PRIME bit 0. No stock wrapper is invoked.

Two isolated builds produce identical 976-byte code without unresolved runtime
helpers. Nine ARM scenarios exercise active/wait/fast-completion outcomes,
absent permission, active writer, inherited mask, incorrect identity, failed IN
status and replacement SETUP during construction. The IN owner remains DONE;
OUT identity is retained after reservation, including cancellation. Exactly
one OUT prime occurs only for the three accepted hardware outcomes.

The combined candidate now places this code at 1402fa00..1402fdd0 and an
eight-byte OUT-owner record at 2000d4d4..2000d4dc. There are 560 bytes of flash
address space after this section before 14030000, not a claim that all future
completion/scheduler code will fit. Combined layout/determinism and execution
plus native status tests pass nine pytest tests in 69.19 seconds. The actual
combined status bytes run the same nine ARM cases; no live status packet was
sent. Production phase-4 dispatch, status completion/retirement and bounded
follow-up for a still-pending PRIME remain unfinished.

Owned-submission implementation follow-up: `tt-metadata-out-status.h` now
implements a bounded zero-byte OUT status prime through trusted I/O callbacks.
It requires CUSTOM lease, exact current SETUP capture, the original IN owner
still DONE, attributed successful IN status, independently quiescent OUT and
idle OUT hardware. It reserves a distinct OUT serial before writing its fixed
dTD (terminated, zero byte count, IOC/Active, zero data-page fields), links the
OUT queue head and primes only bit 0. The zero data pointers describe no payload;
physical-controller validation is still required. SETUP/deadline is rechecked
before and after prime. No result retires IN or OUT, clears the takeover lease,
or permits replay; failures after reservation retain that exact owner.

Native UBSan tests cover active/wait/fast-completion outcomes, failed IN status,
wrong IN identity, busy OUT, replacement SETUP during construction, partial
write failure, absent quiescence and replay. Successful cases require exactly
eight descriptor writes, two QH writes and one selected prime. The IN slot
remains byte-identical. Owned-status, stock-status-boundary and original-status
suites pass six pytest tests. This new status submission is not yet ARM-linked,
called from phase 4, or observed on hardware; its post-prime WAIT still needs
the scheduled bounded observer and eventual completion/retirement path.

The stock task's phase-4 path at 10012e1c dispatches class/vendor callbacks.
When their saved result is zero, an IN control request reaches 10012e62:
it passes context+118 as buffer, endpoint 0 and length 0 to receive wrapper
10011f58. The length is the zero callback result in r3, not context+11c.
This is distinct from the phase-3 IN completion path. NXP UM10430 23.10.8.3
requires a zero-byte descriptor and endpoint prime for the status phase; IN
data completion alone does not complete the control transfer.

`test_metadata_out_status_boundary.py` executes that stock task branch and
the actual candidate entry gate. With lease IDLE it reaches the real dTD
builder with (context,0,context+118,0), regardless of receive count 0 or 20.
With lease CUSTOM, the gate returns 0 and the task reaches its tail without
building a status descriptor. All four cases pass. Only the class dispatcher
is a zero-result spy; no controller behavior is assumed.

This test intentionally demonstrates an incomplete candidate: the current
reservation prevents the stock status receive. It must not be "fixed" by
unconditionally releasing the lease on IN completion or by broadly allowing
OUT submissions, since both bypass lifetime checks. Production integration
needs an explicitly owned zero-length OUT status submission and retirement,
or an equally bounded one-shot handoff to that exact stock status operation.
The custom lease must survive failures/replacement SETUP and release only
after both relevant directions are retired. No firmware or device changed
during this audit; this is not an accepted working control-transfer candidate.

### Separate stock-completion drain policy

Full-sequence execution follow-up: `execute_handoff` no longer seeds a DRAIN
reservation or completed-flush records. It starts with zero takeover state,
executes the real ARM begin and both flush steps, models completion of the two
commanded flushes, and enters the real guarded handoff. Success, mailbox
rejection, unpublished response, replacement SETUP and epoch change all pass
against the existing deterministic combined bytes. Replacement SETUP/epoch
cases do not acknowledge the old completion or prime new data; reservation is
retained. Success still peaks at 184 bytes additional stack. SETUP capture,
publication and claimed software event remain fixture inputs; actual scheduler
delivery is not implied by this full takeover-to-prime chain.

CUSTOM phase 4 is now explicitly included in both isolated and combined stock
entry/return matrices (840 scenarios), proving stock EP0 remains blocked after
handoff. Isolated gate plus native drain tests pass 841 pytest tests. Updated
exact layout, 840 combined gate cases and all five full-chain cases were run
against the prior baseline/two identical combined builds D1gpKX, 27hwDA and
UzC9kf under /tmp/tt-ahb-state-probe.*; no firmware sources changed this turn.
These checks extend executable evidence, not live validation. No device access.

Guarded handoff follow-up: the takeover adapter now exposes a drain entry
requiring an inherited IRQ mask while retaining its task/context/mailbox
checks. The new 76-byte `metadata_takeover_handoff.c` entry holds one outer
guard across drain, transition to CUSTOM reservation phase 4, and the actual
existing task-start/transmit/accounting path. No mask gap separates the last
drain observation from custom submission. Stock EP0 entry gates continue
blocking all nonzero takeover phases. Failed/unpublished/legacy results never
fall back to stock transmission, and the takeover record is not cleared.

Combined takeover adapter is now 1260 bytes; handoff occupies
1402f900..1402f94c. Two deterministic combined builds plus the existing six-test
suite pass (78.31s). The final exact-layout check and three added handoff
scenarios were then executed against those same built directories and passed,
without rebuilding changed firmware. They are now part of the combined suite.
The handoff test executes actual drain, fixed I/O, descriptor builder,
transmitter and task accounting in one emulated lifetime: success issues
exactly one EP0 IN prime after acknowledging only old EP0 completion bits;
wrong mailbox and unpublished response issue none. The hardware acknowledgement
and prime-to-active transitions are explicitly modeled. Peak additional stack
is 184 bytes for success, 72 for mailbox rejection, 176 for unpublished data.

The starting DRAIN state and publication are fixture-owned in these handoff
tests; earlier tests separately exercise reserve/flush. No whole-device
scheduler, actual callback registration or hardware timing is proven. The
CUSTOM lease still needs completion/cancellation release including the control
transfer's OUT status stage. Production scheduler/IRQ integration and the
attribution/terminal obligations remain. No live device or flash access.

ARM follow-up: takeover action 2 now invokes the drain policy in the same
compiled adapter as begin (action 1) and flush-step (action 0). Its fourth
argument is the saved claimed SETUP serial, not a freshly inferred current
event. Before drain it requires stock mailbox busy=1 and selector=1 (SETUP),
as well as the task/mask/writer guards. It never writes the mailbox. The
existing exact software-exclusion prerequisite is still external; these
mailbox checks are vetoes, not a complete proof of stock IRQ integration.

Fixed I/O now permits COMPLETE reads and selected EP0 W1C writes only for the
drain call path. The issued mask is stored at 2000d4d0 (four allocated bytes).
Action 2 returns the drain result enum, not the takeover phase enum; the
reservation remains DRAIN on a successful observation. The adapter grows to
1232 bytes at 1402f300..1402f7d0, within the unchanged flash limit.

`test_metadata_takeover_drain_arm.py` runs the actual compiled begin, both
flush writes, flush completion observation and drain in a single emulated
lifetime. Seven cases cover success, idle/other stock mailbox, wrong saved
serial, queued work, epoch replacement and nonclearing completion bits.
W1C is modeled explicitly and preserves unrelated bits even in the sticky
case. Software event storage and mailbox remain unchanged. All seven cases
also run against actual combined-link bytes. Combined determinism/layout and
1748 ARM scenarios plus isolated/native drain suites pass 14 pytest tests
in 69.87 seconds. No physical controller behavior is inferred from the model.

Remaining work is production scheduler/IRQ integration and the guarded
drain-to-custom-submission transition; the external exclusion proof and
completion attribution/terminal bindings are not resolved by this adapter.
No device, card, flash or live audio access occurred.

`tt-metadata-takeover-drain.h` now implements bounded hardware completion
draining without assigning stock events a fabricated custom submission token.
It requires the retained DRAIN reservation, two completed commanded flushes,
no custom submissions/bindings, zero tracked stock writers, matching epoch,
and the exact claimed SETUP as the only software event. Queued events cause
rejection, not deletion. The caller still must exclude the stock IRQ's own
acknowledgement and account for its separate mailbox; an explicit trusted
software-exclusion prerequisite represents that unfinished integration.

Each attempt consumes remaining observation budget and checks deadline,
SETUPSTAT and EP0 PRIME/FLUSH/STATUS before reading COMPLETE. It writes only
the observed EP0 bits (mask 10001), preserving all other endpoint completion
bits. The issued acknowledgement mask is retained separately from a readback
confirmation. Persistent bits return WAIT; exhausted budget fails with the
reservation still held. READY is a fresh drain observation, not a lease
release or permission to prime. It does not retire or clear the claimed SETUP.

Native UBSan tests cover all four EP0 completion combinations with unrelated
bits, queued work, wrong claimed serial, an existing binding, pending SETUP,
active hardware, deadline expiry, nonclearing W1C, tracked writers and missing
software exclusion (40 matrix cases plus repeated budget exhaustion). Queues
remain byte-identical; no unrelated completion bit is acknowledged. The drain,
takeover and ARM takeover suites pass 17 pytest tests. No ARM drain adapter,
scheduler call or installed image is claimed by these tests. No live access.

### Already-admitted stock wrappers now counted

The shared entry veneer also serves two new return-site BL patches at
10011fa8 and 1001201e. Both replace exact stock `mov r0,r7; pop {r3-r7,pc}`
bytes 3846f8bd. Saved caller LR stays in the original wrapper frame; the shared
guard distinguishes entry versus return by the BL continuation address.
Admitted EP0 wrappers increment a guarded counter at 2000d4cc. Their return
decrements it before reproducing the original result/pop. Other endpoints
do not participate. Counter overflow denies entry; unmatched return latches
UINT32_MAX and cannot silently make the count idle. These error policies are
implemented but counter-boundary fault execution is not yet covered.

Takeover begin/step now rejects nonzero stock-writer count while holding its
guard. This resolves the tracked-wrapper admission window, not every possible
producer: a wrapper already admitted cannot be overlooked simply because the
custom IN slot is idle. All four patches must be installed together before
this counter has meaning; partial/hot installation is not authorized.

The gate grows to 192 bytes, takeover adapter to 756; both remain within their
existing flash slots. One extra four-byte zero-initialized state and two
four-byte return patches are included in the combined link. Six combined tests
pass in 71.61 seconds, including 1741 ARM scenarios. The 672 gate scenarios now
execute both entry and return on admitted paths; the takeover matrix adds an
active-writer rejection.

`test_stock_writer_takeover_interleave.py` additionally runs entry hooks and the
ARM takeover adapter in ONE memory lifetime. For both wrappers and both EP0
directions, takeover rejects while a wrapper is admitted, succeeds after its
return, and then rejects another stock entry. All four cases pass. The stock
wrapper body is omitted in this interleaving test; no assertion is made that
its hardware work has finished just because the CPU wrapper returned. The
subsequent commanded flush remains necessary. Other descriptor writers, stock
reset paths, completion drain and production scheduling are still open, and
the external producer-exclusion argument remains explicit. No live access.

### Takeover reservation and dual-direction flush implemented offline

ARM integration follow-up: `metadata_takeover_arm_probe.c` now supplies fixed
task-context begin/step entry points through one scalar action ABI. Admission
requires the fixed USB context, exact external producer-exclusion permission,
privileged thread execution, zero BASEPRI/FAULTMASK and initially clear PRIMASK.
Under its guard it verifies the current task is the registered USB task. Begin
reads the fixed epoch and raw clock; step uses bounded fixed-register callbacks
that only write ENDPTFLUSH with 1 or 10000. It never acknowledges completions,
modifies descriptors, sleeps, resets or primes. Terminal/rejected calls preserve
the reservation; DRAIN remains distinct from permission to reuse.

Two isolated builds produce identical 744-byte code at 1402f300..1402f5e8
without runtime helper dependencies. Compiler frames are 24 bytes for the task
entry and 32 for flush-step (callbacks zero), excluding any future caller.
Fourteen actual-ARM scenarios exercise initialization, repeated-init rejection,
two issued flush writes, modeled hardware completion, DRAIN, sticky timeout/
epoch/busy failure, invalid proof/action/context and processor/task guards.
No device callbacks are spied: only controller completion is modeled by the
test clearing the emulated register between invocations.

The adapter is linked/extracted in the combined candidate, and its actual
combined bytes pass the same execution matrix. Combined layout, deterministic
builds and 1740 ARM scenarios plus native takeover tests pass in seven pytest
tests (66.00 seconds). The production scheduler still does not call this
adapter, and no independent producer-exclusion provider or old-completion drain
exists. Its current permission remains fixture-owned. No live access occurred.

`tt-metadata-takeover.h` introduces a separate 64-byte reservation for an old
stock transfer; it does not fabricate a custom submission token. Initialization
requires empty state, idle custom slots, valid epoch/budgets and independent
exclusion of already-admitted producers under the shared guard. It then drives
the existing bounded flush engine for BOTH EP0 directions. Each step rechecks
both, including a direction previously observed DONE. Failed/restarted epochs,
timeouts, exhausted budgets and reactivation retain a nonzero failed reservation.
When both flushes complete, the terminal stage is DRAIN, not ready-to-prime.
No API clears the reservation or drains old completions yet.

The actual stock entry guard now checks this reservation before custom IN
ownership. Any nonzero takeover phase blocks both EP0 directions, while other
endpoint numbers continue normally. The combined candidate reserves zeroed
state at 2000d48c..2000d4cc and expands the flash guard from 84 to 104 bytes.
The gate and state fit without moving prior sections; its veneer still ends
at the local SRAM boundary. This is candidate allocation, not runtime proof.

Native UBSan tests cover initial dual flush, idle-to-DRAIN, permanent prime/
flush/status activity, timeout, epoch replacement, reinitialization rejection,
false/truthy exclusion, existing custom owners, clock wrap and OUT reactivation
while IN remains pending. The state-machine native test passes. The ARM entry
matrix expands to 672 cases across all four reservation stages. Combined-link
determinism, layout and 1726 ARM scenarios pass in five pytest tests (68.08s).

Important integration boundary: the reservation state and gate are linked in
the combined candidate, but takeover begin/step currently execute only in the
native harness; no ARM caller initiates them. Already-admitted producer
exclusion, old-completion drain, SETUP revalidation and transition to custom
ownership remain required. No unconditional proof flag or auto-release was
added. No device, SD, firmware installation or live flush occurred.

### SETUP acquisition also does not retire the old transfer

NXP UM10430 23.10.8.1.1 and 23.10.8.1.2 explicitly require software to flush
and deallocate pending prior control phases before linking new descriptors.
SETUP acceptance is not an automatic ownership handoff. Section 23.10.11.5
provides the commanded-FLUSH / wait-clear / STATUS-check / retry procedure,
and warns against waiting in an ISR. The existing bounded flush engine models
that procedure; its owned-submission wrapper cannot represent an untracked
stock transfer and must not be given a fabricated custom submission identity.

`test_stock_setup_handoff.py` now executes the complete stock SETUP copier
10011ee4 and its real endpoint-index helper, rather than replacing either
with a spy. Sixteen cases cover old EP0 OUT/IN/both/idle state, replacement
during tripwire acquisition and incoming mask 0/1. Modeled W1C and tripwire
invalidation cause the actual loop to recopy the replacement packet. It returns
8 bytes and clears SETUP/tripwire while old PRIME/FLUSH/STATUS/COMPLETE and both
dTDs remain unchanged. Only SETUPSTAT and USBCMD are written. All 16 cases pass.

This locates the required takeover work after coherent SETUP capture and
before descriptor construction, not inside the copy routine. Integration needs
a distinct stock-to-custom takeover reservation that blocks new stock EP0
submissions during the bounded flush, drains old completion ownership, then
revalidates the captured SETUP before custom reservation. The reservation must
also account for stock producers already past the entry guard. The existing
entry veto only covers an already-owned custom IN slot; it does not implement
this takeover reservation. No code here grants missing hardware authority.
These are offline instruction tests, not physical flush/latency proof; no
device or firmware writes were made.

The receive-API rejection path's previously generic "cleanup" label is now
resolved: 10013090 calls 10011e94, which reads/writes ENDPTCTRL[n] at
400061c0+4*n, setting RXS bit 0 or TXS bit 16. The wrapper then ORs the
endpoint mask into context+ac. NXP UM10430 section 23.6.23/Table 421 identifies
these as stall bits, not flush/completion state. The actual flush routine
10011e34 was already distinguished in PHASE6-READER-WIRE.md.

New `test_stock_stall_not_retirement.py` executes both complete stock routines
from the hash-pinned image with six endpoint directions/numbers, two mask
states and busy/idle modeled registers. All 24 cases return while leaving
PRIME, FLUSH, STATUS, COMPLETE and descriptor bytes untouched. The only MMIO
accesses are one endpoint-control read/write; the only nonstack SRAM write is
context+ac. Together with the receive-direction and entry-gate regressions,
241 tests pass. This rules out treating the rejection wrapper's return as a
stock-to-custom idle handoff. It does not measure physical stall behavior.
No firmware build, placement or device access occurred in this audit.

## Latest integration: stock-wrapper ownership veto

Both stock wrappers begin with `push {r3-r7,lr}` followed by the same four-byte
`tst.w r1,#0x80`. The combined lifecycle candidate replaces that TST at
10011f5a and 10011fda with BL to a shared eight-byte veneer at 10017ff8.
The 84-byte guard at 1402f200 inspects the IN slot and sticky failure flag
under PRIMASK. An EP0-IN-selected operation is rejected with stock return 0
before descriptor construction when any ownership field or failure is set.
Unrelated endpoints and an entirely idle, nonfailed IN slot continue through
the reproduced TST. The selected-bit mask also conservatively blocks endpoint
aliases whose stock PRIME calculation selects EP0 IN.

The guard restores its incoming mask before returning or continuing: it does
not run the potentially blocking stock wrapper with a newly held IRQ mask.
It preserves the original TST's carry/overflow behavior by restoring APSR before
reproducing it. Initial inspection caught a missing flag restore; corrected
tests exercise carry, overflow and saturation preservation. Extra stack is
24 bytes beyond the original 24-byte wrapper frame. No state or MMIO write
is made; only stack writes occur.

`test_metadata_stock_owner_gate.py` passes 168 actual-instruction scenarios:
both pinned stock entry sites, six endpoints/aliases, seven ownership/failure
states and both incoming masks. Tests stop at the real stock continuation or
caller return, checking restored arguments, callee-saved registers, mask,
stack, flags and unchanged ownership. They do not execute the remaining
stock wrapper or prove hardware timing.

The same 168 cases execute from the combined-link bytes. A clean repeat of
`test_metadata_lifecycle_combined.py` passes five tests in 69.80 seconds,
covering deterministic/nonoverlapping layout and 1222 ARM scenarios. The first
run correctly rejected a source edit between its two compilations; that mixed
output is not accepted evidence. Seventeen added lifecycle sections now total
2440 bytes, ending at 1402f254; the near veneer ends exactly at 10018000.

This is one necessary overwrite veto, **not a production attribution provider**.
An already-admitted stock transfer, another producer entering after admission,
reset/SETUP lifetime handling and other descriptor writers remain obligations.
The initial legacy-to-custom handoff must prove retirement; current slot contents
plus idle MMIO still do not prove it. The attribution and terminal harness
bindings remain explicit. No image installation or TT/SD access occurred.

2026-08-31. Offline evidence only; no stock hooks changed.

## Direct incoming branches

Hash-pinned stock image 0, primary elements plus secondary payload, Thumb BL
and unconditional B.W scan. All eight candidates below have raw instruction
evidence. This is **not** a complete indirect call graph.

| Source | Target | Inspected role |
| --- | --- | --- |
| 1000c330 | 100127d2 | Class-request handler 1000c218, registered with dispatcher 10012656 |
| 100127ce | 10011fd8 | Status helper's tail transfer with endpoint 80, null buffer, zero length |
| 100127e6 | 10011fd8 | Data helper's call with endpoint 80, context cursor, min(remaining,64) |
| 10012936 | 100127c8 | Task's successful standard-request handling |
| 10012df8 | 100127d2 | Shared task data-send site, including vendor setup handling |
| 10012e00 | 100127c8 | Task status-send site |
| 10012ed2 | 100127c8 | OUT completion followed by vendor phase-2 exact-success result |
| 10012f2e | 100127d2 | IN completion fallback after phase-3 callbacks |

The caller at 1000c330 is **not** a false literal match: instructions load a
byte result from SP+0xf, test it, move context r5 to r0, and BL the data
helper. The initial Ghidra database had no enclosing function, but existing
`audio-descriptor-init.txt` and fresh raw evidence resolve it to **1000c218**.
Registration at 1000c4de loads the Thumb pointer 1000c219 from 1000c538 and
calls 10013146 with context and object. The registrar stores that pointer at
context+cc+4*index and the object at context+ec+4*index, increments the byte
count at context+10c, and rejects an index above seven. Dispatcher 10012656
reads these arrays and invokes the callback synchronously with context, phase
and object. Task 10012800 calls this dispatcher, including at 1001284a and
10012f02. This establishes a task-mediated path, not exclusive callability.

`test_stock_ep0_class_registration.py` executes the actual registration
call site, registrar, dispatcher, handler and IN data helper. Only the final
transmit wrapper is a spy. Both first and last callback slots work. For the
tested phase-1 class query (type a1, request 1, value 0100, index 1000,
length 4), the handler submits the four-byte value **48000** and returns 1.
Phase 3 and vendor type c0 return zero without submitting. This is a stock
reported value, not a measurement of clocks or proof of adjustable rates.
Raw type gating rejects non-class requests before the query fields are read.

The new nine registration/raw-evidence tests plus the previous 61 caller/
continuation tests pass **70 cases**. This removes the unexplained caller as
evidence of an independent background sender. Indirect alternate callers,
task/IRQ exclusion and previous hardware transfer ownership remain separate
proof obligations. No new blanket quiescence permission follows from this.

## Zero remaining bytes do not suppress a second IN submission

Actual stock instructions at 10012ef2..10012f32 perform the following for
an IN vendor request:

1. Call dispatcher 10012656 with phase 3; save its result at SP+0x14.
2. If the vendor callback exists, call it with phase 3. **Only result 1**
   overwrites the saved result with 1; other values leave it unchanged.
3. If the saved result is zero, call data helper 100127d2. There is no
   remaining-length guard at this call site.
4. The data helper calls 10011fd8 even when its selected length is zero.

Consequently accounting a completed 20-byte metadata reply by setting its
remaining count to zero is not a complete integration: stock phase-3 fallback
can still submit a zero-length IN transfer. That transfer is not automatically
the required control-transfer status stage (an IN control request has an OUT
status stage). The test identifies a possible stock submission, not proof of
what the physical controller will transmit.

The new ARM test uses exact stock task/helper bytes and spies only on the
class dispatcher, vendor callback and low-level transmit wrapper. Sixty
combinations cover remaining counts 0/20/64/65, dispatcher results 0/1/2,
and absent/vendor results 0/1/2/ffffffff. The critical counterexample is
dispatcher=0, vendor=0 or 2, remaining=0: a wrapper call still occurs.
Returning internal task-action enums directly therefore remains invalid.

## Required integration boundaries

### Conditional IN attribution implementation (2026-08-31)

Combined-link follow-up: `build_ahb_state_probe.sh --with-spifi-in-attribution`
adds the provider to the existing shared-core lifecycle profile. It occupies
224 bytes at `1402fedc..1402ffbc`, immediately after the existing OUT status
adapter, leaving 68 bytes below `14030000`. Linker assertions protect both
boundaries; no limit was enlarged or prior section moved. It uses the existing
shared submission validator and actual publication/observer symbols. The old
attribution address remains a conditional linker default for older fixtures;
this profile resolves the symbol to actual code instead.

The first combined execution check confirms only `lifecycle-status_route.bin`
changes among baseline binary sections; the added binary is the provider.
The route shrinks from 78 to 68 bytes because its call no longer needs the
far-address thunk. Eight full stock completion/capture executions use the
actual combined provider and shared validator, without an attribution spy.
Compiler-reported provider frame is 56 bytes, not a whole-IRQ stack bound.
The separate cancellation terminal remains a harness address.

This profile is based on the historical shared-core lifecycle placement,
not the currently installed AHB-monitor/retained-diagnostics layout. Unifying
those layouts, hardware ownership provenance and rejected-owned completion
containment remain necessary. The build tool still does not package or flash
an image. The completed fresh regression run passes **251 tests in 126.29
seconds**, including baseline plus two independent combined builds, binary
equality, nonoverlap, real symbol resolution, eight combined IRQ executions
and the isolated/capture/stock-ack suites. Lifecycle section extraction now
loads the large sparse ELF once instead of once per section. An earlier run
was invalidated by editing that shell script during execution; it failed with
`y: command not found`. The complete passing run started after edits finished.

`tests/metadata_in_attribution_arm.c` implements the formerly external IN
original-status provider for offline integration. It requires held PRIMASK,
privileged execution, no outstanding stock writers, CUSTOM takeover ownership,
a valid ARMED IN slot, matching lease/publication/observer epochs and serial,
consumed publication, and a nonfailed observer with valid timeout metadata.
Only the two fixed USB context descriptor bases are read; no controller pointer
is followed. Original token error bits do not erase identity: failed transfers
still require attributed cleanup. Rejection does not write caller outputs or
ownership state. Because `tt_submission_valid` latches failure, the provider
checks a private 32-byte snapshot rather than passing the shared record.

All software records are linker symbols. Deterministic isolated builds and
126 ARM executions cover historical submission address `20003cac` and retained
diagnostic address `20003eac`, three original statuses and 21 identity/admission
conditions. Eight additional executions replace the former attribution spy
with this real adapter inside the patched status route and full stock IRQ
completion block. Original capture, subsequent token mutation, callback and
exact W1C ordering remain intact for IN-only and simultaneous OUT/IN flags.
The provider/capture/stock-ack suites pass **250 tests in 2.28 seconds**.

These checks are conditional on CUSTOM having been established by the genuine
exclusive takeover/drain/prime chain and on every producer honoring the lease.
The test initializes that provenance; the adapter does not invent a proof of
it from matching fields. The adapter also does not handle rejected-owned IRQ
containment, publish a completion, or establish DMA retirement. Isolated code
address `1402e400` is not a combined allocation. No complete candidate was
packaged or installed. Combined placement, producer coverage, containment and
task retirement remain necessary before live activation. Phase 6 is incomplete.

### Full stock-wrapper writer-lifetime execution (2026-08-31)

`tests/test_stock_owner_full_wrapper.py` executes both patched stock wrapper
entries, the real descriptor builder, PRIME store/wait, and patched return in
one ARM run. The earlier owner-gate test stopped after admission and manually
resumed at the epilogue; this test removes that gap. Sixteen cases cross OUT/IN,
inherited PRIMASK 0/1, and normal completion, descriptor busy, PRIME busy, or a
takeover reservation injected after admission.

Every observed descriptor/QH/PRIME write occurs while the stock writer count
is one. Both busy loops retain that count and do not reach the return hook.
Successful wrapper return decrements it to zero, preserving stack, mask and
the stock 20-byte result. A reservation arriving at builder entry does not
abort the already-admitted call: the counter remains one until the actual
return. Consequently a takeover provider must reject that interval even
though the reservation already blocks new wrapper entries. The fixture
models memset and controller PRIME acceptance; it does not simulate DMA.

Crucially the dTD still has Active set when the counter reaches zero. The
counter can establish the end of these software calls, not hardware retirement;
the existing flush/drain/attribution chain is still required. This result also
does not cover unhooked indirect/interior descriptor writers. The full-wrapper,
owner-gate and stock-descriptor suites pass **876 tests in 5.93 seconds**.
No firmware changes, packaging, or live device requests occurred.

- Intercepting only 10012df8 cannot account for every stock IN submission.
  Both helpers converge at 10011fd8, making that wrapper a candidate common
  ownership boundary; indirect entries and other direct MMIO writers still
  need exclusion/attribution checks.
- Explicitly claim phase-3 completion for our exact active metadata transfer
  so stock does not perform its fallback. This must depend on a valid lifecycle
  identity, not simply matching request bytes or unconditionally returning 1.
- Preserve legacy behavior for unrelated standard, class and vendor transfers.
- Handle SETUP replacement, cancellation and previous stock-transfer retirement
  before preparing another descriptor. An idle custom slot does not establish
  hardware quiescence or prove the stock wrapper has no outstanding transfer.
- Keep the existing phase-1 result rule: nonzero-but-not-1 can prime before
  the task later stalls. Phase-1 and phase-3 need separate explicit adapters,
  not a shared assumption that any nonzero return claims a transfer.

## Reproduction and scope

`tests/test_stock_ep0_in_callers.py` pins the full scanner result and new raw
export, then executes the continuation matrix. Together with
`tests/test_stock_metadata_prime.py`, **102 tests passed**.

Raw evidence lives under `evidence/derived/firmware/phase6`:
`ep0-in-candidate-c330-raw.txt`, `reader-task-complete-raw.txt`,
`metadata-in-prime-raw.txt`, and `metadata-task-vendor-prime-raw.txt`.
`ep0-class-prime-caller.txt` preserves the initial missing-function result.
The later `ep0-extra-handler-raw.txt`, `ep0-extra-registration-raw.txt`,
`ep0-register-handler-raw.txt` and `ep0-dispatcher-raw.txt` resolve the actual
registration and class filtering independently of that database omission.

No ownership permission, stock patch, controller access or flash image was
created. Phase 6 remains incomplete.

## PRIME readback echo audit (2026-08-31)

The stock audio writer cannot be excluded from EP0 ownership merely because
its selected endpoints are EP3. Constructor bytes at 1000c474 establish masks
00080000 (IN) and 00000008 (OUT), but the writer at 1000be64 ORs that mask
with the complete ENDPTPRIME readback before storing at 1000be68. A readback
containing EP0 IN bit 16 is therefore written back even for an EP3 operation.

Both generic wrappers have the same pattern:

| Writer | OR instruction | Store | Selected mask source |
| --- | --- | --- | --- |
| Audio | 1000be64 | 1000be68 | r2, object +14/+18 |
| Receive wrapper | 10011f8a | 10011f8e | r6, endpoint-derived |
| Transmit wrapper | 10012000 | 10012004 | r6, endpoint-derived |

NXP UM10430 Rev 3.1, section 23.6.19 and Table 417 (local reference
`evidence/reference/nxp/UM10430.txt`, lines 31356 onward) specifies R/WS:
writing one requests priming; hardware clears the bit after successful prime.
Hardware also momentarily sets bits during automatic re-priming as a dTD
retires and the queue head updates. Interrupt masking cannot freeze those
hardware transitions. Replaying the entire readback can therefore reassert
an unrelated bit that hardware cleared between the read and write.

`tests/test_stock_audio_prime_echo.py` executes both raw audio suffixes.
`tests/test_stock_wrapper_prime_echo.py` executes both raw generic wrapper
suffixes, with all six supported endpoint numbers in both directions and
five readbacks. The model clears PRIME after the load, before the OR/store.
Original instructions write `selected | readback`. Experimental same-size
patches write only `selected`: two NOPs at the audio OR, and `mov r2,r6; nop`
at the generic ORs. These changes exist only in emulator memory. Generic
tests begin after descriptor creation and mask derivation, supplying r6;
they do not prove either operation or the later polling loop.

Combined reproduction:

```
python -m pytest -q -p no:cacheprovider tests/test_stock_wrapper_prime_echo.py tests/test_stock_audio_prime_echo.py tests/test_usb_gap_audio_indices.py
```

Result: **263 passed** (240 wrapper cases, 20 audio cases, 3 index tests).
This proves actual instruction store values under the modeled interleaving,
not physical timing, nor that the echo caused the historical A+D lockups.

Integration consequence: fixing only the custom metadata transmitter or the
generic IN wrapper leaves other known writers capable of echoing EP0 IN.
The combined candidate must account for all three known writers; eliminating
readback echo still does not prevent a legitimate selected EP0 submission.
Stock ownership, completion attribution, terminal retirement and fresh
no-reprime evidence remain required. The offset-based inventory is not an
exhaustive computed/indirect MMIO writer proof. No candidate was packaged or
installed, and no TT/SD access occurred during this audit.

### Guarded image composition follow-up

`tools/probe_prime_corrections.py` now applies all three corrections together
to the hash-pinned stock MainCode image, in memory. It resolves runtime sites
through validated primary load descriptors, requires unique mappings and
exact original opcodes, preserves every instruction span, refreshes the CRC,
and checks that only the three four-byte spans and primary CRC can change.
The secondary object and every load descriptor remain unchanged. It refuses
already-patched, modified, and therefore also previously extended candidates;
it deliberately does not weaken source identity checks to compose blindly.

`tests/test_prime_correction_image.py` verifies deterministic output, validated
CRCs, exact stock recovery by restoring the three spans and CRC, unchanged
secondary bytes, and five corrupted input rejections. With the two instruction
echo suites: **266 passed**. The restoration check is a byte-level proof, not
a physical rollback test. No output firmware file or installer was created.

The existing `probe_spifi_tail.py` also accepts only pinned stock, so these two
transforms cannot simply be chained. A combined composer must derive both
changes from the same pinned source and explicitly union their allowed spans,
then validate the final descriptors, checksums and flash erase footprint.
Completion/cancellation task integration remains a separate missing component;
this PRIME-only result is not a complete monitor candidate or ready to flash.

### Joint PRIME/SPIFI composer

`compose_with_extension_for_offline_test` now derives both transforms from
the same pinned stock input and merges their disjoint changes in memory.
It verifies that the extension still has the original instructions at each
patch site before merging, refreshes checksums, and enforces the exact primary
patch/CRC change allowance relative to the extension. Primary load descriptors
and every secondary footprint field remain equal to the extension-only result.
The full-image hash is intentionally excluded from the footprint comparison:
the first test run exposed that comparing it wrongly rejects every corrected
image. No footprint fields were relaxed to fix that verifier mistake.

Composition tests cover payload sizes 1, 255, 256, 257 and the full 12032-byte
candidate capacity, empty/oversize rejection, patched-input rejection,
determinism, and byte-identical secondary data versus the extension-only
transform. Together with correction-image and instruction tests, **273 passed**.
The metadata/flush relocation test also composes its actual built seven-piece
flash payload, rather than relying only on synthetic payloads.
Its corrected rerun passed **1 test in 47.73 seconds**, including baseline and
two deterministic relocated builds: **274 passing tests across the two runs**.

This joins two image transforms, not the complete monitor installation:
the other primary hooks/state, completion/cancellation integration, terminal
retirement and physical U6 installation/recovery proof remain outstanding.
No resulting image is written to disk or hardware by these APIs/tests.

### Cancellation retirement policy (offline)

`firmware/tt-metadata-cancel-retire.h` connects a successful bounded flush to
the existing completion retirement policy without reacquiring event identity.
It accepts the original handoff's serial/epoch, resolves that exact claimed IN
completion, and requires matching publication generation, observer owner and
flush owner. It rejects a changed bus epoch since flush, wrong direction,
unissued/non-DONE attempt, failed terminal status and invalid timeout metadata.
The separate external quiescence permission must equal exactly 1. This helper
does not manufacture that permission from flush DONE or from idle registers.

`metadata_cancel_chain_test.c` now exercises this helper instead of directly
calling generic retirement. Its 24 chains cover successful cleanup and faults
including replaced events, changed owners/epochs, pending PRIME/completion,
missing binding, armed publication, invalid context and replay. The simulator
owns all actors; its computed quiescence flag is not a production detector.
Successful retirement clears the binding, active event and submission slot;
the flush attempt remains unchanged, so an old attempt cannot silently become
new initialization storage. Rejected paths retain the submission.

Native chain/admission/decision suites pass **3 pytest tests** (the chain
executable runs 24 scenarios plus its inherited transmit regressions), compiled
with warnings-as-errors and undefined-behavior sanitizer. The ARM worker still
ends at a harness stop: this policy has not yet been connected to that terminal,
and task/IRQ exclusion, fresh hardware attribution/no-reprime proof, storage
reuse and stock task continuation remain required. No hardware accessed.

### ARM cancellation retirement adapter (isolated)

Inspection of `reader_completion_retire_task.c` confirms that the older task
adapter accepts external quiescence; it does not produce that proof. The new
`tests/metadata_cancel_retire_arm_probe.c` likewise requires independent caller
exclusion/attribution across the call. Its fifth ABI argument must equal 1 and
is fixture-owned, not a new USB command or production authorization source.

The adapter validates privileged USB-task context, rejects masked/exception
entry, saves/restores PRIMASK, then reads PRIME, FLUSH, STATUS and COMPLETE
once each under the guard. Any EP0 IN bit vetoes retirement. Other endpoint
bits are preserved and do not veto. These observations are not atomic against
hardware and cannot independently establish no-reprime. Only after these
vetoes does it invoke the saved-identity cancellation retirement policy.
It performs no MMIO writes, sleeps or attempt reinitialization.

Two deterministic builds produce **688 bytes** at isolated address
1402ec00..1402eeb0, with no undefined symbols. Compiler frame reports are
56 bytes for the adapter, 24 for completion resolution, 16 for submission
validation, and 0 for event validation; these are individual frame reports,
not a whole-task stack bound. This linker placement is not yet allocated in
the complete candidate.

`tests/test_metadata_cancel_retire_arm.py` executes the actual ARM in 20
success/fault cases, checking exact four-read ordering, no MMIO writes,
mask/SP restoration, unchanged attempts and rejected software state, and
successful slot/event/binding retirement. With native cancellation chains,
**21 tests passed**. There is still no production provider of the fifth-argument
proof and no worker-to-adapter link. The next integration must preserve the
saved serial/epoch while obtaining independent exclusion; simply passing 1
because all four reads are idle would violate the prerequisite.

### Receive-side direction closure and descriptor termination

The raw BL/B.W scan of pinned primary and secondary code finds exactly three
direct callers of receive wrapper 10011f58: 10012e6a (USB task), 10012f9e
(vendor phase-4 adapter), and 10013204 (generic receive API). Actual stock
direction guards now execute in `test_stock_receive_direction.py`:

- Task and vendor paths select endpoint 0 OUT for either SETUP direction.
  IN requests select a zero-length OUT status transfer; OUT requests retain
  their receive length. The vendor OUT branch sets its buffer to context+2a.
- Generic API 100131bc calls direction helper 1001308a. For IN endpoints it
  calls stall wrapper 10013090 and returns zero, never reaching the receive wrapper.
  For OUT endpoints it passes the selected endpoint and caps length by the
  endpoint capacity. Cleanup is a spy in this test: its effects are not proved.
- The same scan finds only two direct builder callers, 10011f6c and 10011fec,
  within the receive/transmit wrappers. This is not an indirect-call proof.

Thus the known receive caller paths cannot *select* EP0 IN for submission.
They can still echo EP0 IN through stock PRIME readback unless corrected;
the previously tested correction remains necessary. This narrows legitimate
EP0 IN submission auditing to the transmit wrapper's callers, while receive
cleanup, indirect entries and other controller writers remain in scope.

The stock builder at 10011aba..10011abc explicitly writes next-dTD=1 after
clearing the descriptor. The custom fixed descriptor matches this terminated
single-dTD form. NXP UM10430 sections 23.10.11.2–.5 distinguish terminating
the chain, descriptor completion, and commanded flush. Termination prevents
following another descriptor from this link; it does not prevent software
from rebuilding/relinking/priming the same descriptor later, or prove that a
completion bit is attributable to our submission. Consequently it cannot
replace caller exclusion or completion attribution.

Direction inventory/48 caller cases plus the existing raw-stock descriptor
comparison and bounds tests passed **96 tests**. Initial fixture failures were
corrected by loading the complete four-byte vendor BL instruction and expecting
the vendor branch's actual context+2a buffer rather than the IN buffer. No
firmware behavior was changed to satisfy these tests. No hardware access.

### Stock completion ordering: status is modified before callback

Actual stock IRQ instructions at 100120b8..1001212e read ENDPTCOMPLETE into
the IRQ stack, then process selected endpoint bits. For EP0 IN the order is:

1. 100120f4..100120fe resolves the dTD base through the stock callback table's
   context and reads EP0 IN token at base+24 (2000d024 in this mapping).
2. 10012100..10012104 ORs Halted (40) into the token and stores it.
3. 10012106..10012114 rereads and ORs Active (80) into the same token.
4. 10012116..10012122 calls the registered callback, if present, with phase 3.
5. 10012124..1001212a writes exactly 00010000 to ENDPTCOMPLETE (W1C).

The two descriptor writes happen even without a callback. They affect the
dTD token, not the QH overlay. Consequently a callback sees original_token|c0:
it cannot recover the controller's original Halted/Active flags from those
bits. This is stock software behavior, not evidence that DMA is currently
active or that an originally successful transfer failed. The reason stock
sets them is not established by this instruction trace.

`tests/test_stock_completion_ack_order.py` executes the pinned instructions
over six initial tokens, with/without callbacks, and with IN-only/IN+OUT
completion masks. It records exact descriptor-write/callback/ack order; stock
acknowledges OUT separately with 1 and IN with 10000. The callback is a spy,
not the actual task notification body. Together with the retirement ARM tests,
**44 cases passed**. No hardware or firmware image changes.

Integration consequence: completion attribution that inspects original dTD
status must intercept before 10012100 (or preserve the token before that
mutation), not merely replace the callback at 10012122. Replacing only the
later W1C store is also insufficient to preserve original status. The existing
completion-publish/ack helper must replace the owned path's acknowledgement,
not run beside stock acknowledgement; unrelated endpoint processing must stay
intact. Mapping the actual callback/task wake and validating exclusive ownership
remain open before selecting an installed interception point.

### Actual mailbox callback inside the IRQ sequence

Stock initialization at 10013032..10013046 registers callback 100126c5 for
both EP0 directions through 1001311c. Existing pinned registration tests verify
the endpoint-index mapping to table+40/+44. Callback 100126c4 reads busy word
10004b68: if nonzero it returns 0 without recording or signalling anything.
Otherwise it writes the phase to 10004b58, sets busy=1, calls semaphore signal
1008446e with object 10004b60, and returns 1. The IRQ does not test this return
before acknowledging the corresponding ENDPTCOMPLETE bit.

`test_stock_completion_ack_order.py` now executes that actual callback within
the raw IRQ block, instead of relying only on a Python mailbox model. The
semaphore signal remains a spy, so this establishes publication/signal-call
ordering rather than actual scheduler execution. With a preoccupied mailbox,
the old selector remains unchanged and no signal occurs, yet IN is acknowledged.
With both OUT and IN bits present and both callbacks installed, OUT publishes
phase 2 first; IN then encounters busy and is acknowledged without publishing
phase 3. This is a conditional counterexample, not proof that both hardware
completions occur together in ordinary stock use or caused a historical lockup.

The expanded IRQ matrix plus existing registration/handoff tests pass **65
tests**. A first harness run lacked the memory mapping for the signal spy at
1008446e; extending the emulator map fixed that fixture, not firmware code.

Integration consequence: a cancellation worker that sleeps while the stock
mailbox remains busy cannot rely on stock callbacks to retain intervening
completions. Merely preserving the signal call or clearing busy early is not
enough: the replacement needs distinct pending-event ownership and task-tail
handling that cannot clear a newer event. The existing custom event queue and
binding policies address storage/identity, but their IRQ publication, wake and
task-consumption adapters still need one combined integration. No hardware
access, acknowledgement hook, or installed scheduler change was made here.

### Stock IRQ → custom queue → task consumption composition

`tests/test_stock_irq_custom_queue.py` now loads compiled event-pump,
completion-core and completion-ingress bytes from `--with-completion`, and
executes them as both callbacks inside the real stock IRQ completion block.
The two submissions are explicitly pre-owned/attributed by the fixture; this
does not establish that callback substitution is safe on the physical TT.

With both completion bits set, both events publish and signal, even while
the stock mailbox is busy. Its busy/selector words remain unchanged. If a
different custom event is already active, the task pump returns PENDING without
consuming either new completion. After that old software event is retired,
the real ARM task-pump core claims OUT then IN and the guarded completion core
retires each exact binding. It drains both without waiting for a separate wake
per event. Signal/wait calls are RTOS spies, not an executed scheduler.

Queue-full and signal-failure cases set sticky submission/event failure and
retain submission identities, rather than pretending successful delivery or
releasing descriptors. The old custom active record is also retained. Stock
acknowledgement still occurs in this experiment even on failure: this test does
not replace the required owned acknowledgement/attribution integration.

Six composition cases passed; with stock IRQ/mailbox and wake-contract
regressions, **70 tests passed**. Unlike the prior isolated ingress checks,
this executes the raw IRQ, compiled publication and subsequent task drain in
one emulator state. Still missing: original-status capture before stock dTD
mutation, independent exclusion, actual task-loop/tail replacement, recovery
behavior after sticky failure, and a production IRQ registration. No hardware
access or installable image was produced.

### Original completion-status record

`firmware/tt-metadata-completion-status.h` adds a 12-byte one-shot record of
submission serial, submission epoch and original dTD token. Capture requires
the caller's independently attributed identity to match an ARMED IN slot;
it rejects nonzero record storage, replay and permission values other than 1.
It neither changes submission phase nor acknowledges hardware. The record
must be captured before stock 10012100 changes the token and retained until
separately proven retirement. No RAM address or production hook is allocated yet.

The success predicate rejects missing/mismatched identity, Active, Halted,
data-buffer error, transaction error, and nonzero remaining IN bytes. IOC
alone is accepted. These checks follow local NXP UM10430 section 23.10.11.4;
they classify the captured status, not independently prove attribution or
hardware quiescence. Failed status remains recorded for cancellation evidence.

`metadata_completion_status_test.c` tests eleven token patterns and nine
capture rejection cases, plus replay/null/wrong-identity checks, with
warnings-as-errors and undefined-behavior sanitizer. Together with stock IRQ
ordering tests, **61 pytest tests passed** (the new native matrix is one test).

Important remaining integration: the current phase-3 decision helper proves
claimed lifecycle identity/accounting, but does not consult this new record.
Its COMPLETE enum must not be promoted into a claim of successful USB delivery
until original-status capture and this predicate are connected to the same
resolved token. Similarly, the new record must not be cleared merely to admit
the next IRQ; reuse belongs after retirement. No hardware accessed.

### Original status is now required by the completion decision

The preceding integration gap is partly closed: `tt_metadata_completion_decide`
now requires the original-status record and checks it against the independently
resolved completion token before returning COMPLETE. Missing/wrong-owner status,
Active/Halted/transaction/buffer errors, or remaining IN bytes return CANCEL.
Legacy requests retain their prior path. This is a mandatory argument, not an
optional compatibility path that bypasses the status requirement.

The ARM decision probe references a provisional isolated record at
2000d480..2000d48c, inside the gap reclaimed only by the SPIFI-flush variant.
It is not safe to overlay that address on older SRAM-flush builds or installed
firmware. There is no production capture hook or initializer there yet; the
tests supply attributed records. The compiled decision grows from 464 to
**520 bytes**, still before the route at 1402e600. Its reported own stack frame
remains 20 bytes and the existing route/worker stack checks pass.

Native decision coverage grows to 140 mode/fault combinations. ARM coverage
adds missing status, wrong status owner, active/error status and remaining-byte
cases through actual stock phase-3 continuation and the cancellation worker.
These cases take cancellation without stock IN fallback on the routed path;
the deliberately unsafe direct-enum cases continue to demonstrate that hazard.
Results: **1346 passed, 1536 skipped** for decision, native cancellation chain
and ARM completion suites. Skips are the existing non-worker/controller matrix
combinations, not failures or evidence for unexecuted behavior.

The remaining gap is now capture/attribution and lifecycle integration, not an
unchecked COMPLETE decision: until a guarded pre-mutation capture populates
the record for the same token, completion fails closed. No hardware accessed.

### Guarded ARM original-status capture

`tests/metadata_status_capture_arm_probe.c` implements the capture ABI as
four scalar arguments: original token, saved serial, saved epoch and independent
attribution permission. It requires PRIMASK=1 and privileged execution, leaves
the mask unchanged, and invokes the one-shot capture policy. There are no
descriptor/MMIO reads or writes, wake calls or completion publication: the
future hook must supply the actual pre-mutation value and independently saved
identity while retaining exclusion through publication.

Two deterministic isolated builds produce **164 bytes** at
1402f000..1402f0a4, referencing the provisional 12-byte record at 2000d480.
`test_metadata_status_capture_arm.py` executes capture, attempts replay, then
executes the actual stock OR/store instructions at 10012100..10012116 in the
same emulator state. The record retains the original token while stock changes
the dTD to original|c0. Seven token values by nine admission/fault cases cover
errors, remaining bytes, unmasked/unprivileged entry, false/truthy permission,
wrong identity, completed slot and occupied record. Error status is captured
as evidence, not discarded; the separate completion predicate rejects success.

With the native status matrix, **64 tests passed**. The unprivileged case tests
rejection, not mask preservation through Unicorn's unprivileged special-register
view (which reads zero). Privileged cases check mask and SP preservation and
restrict stores to stack/private record before the stock mutation stage.

This test invokes capture and stock continuation as separate emulator stages;
it does not claim a working patched branch/trampoline. Production identity
attribution, the actual pre-mutation hook, combined memory allocation, record
reuse after retirement and installation remain open. No hardware accessed.

### Executed pre-mutation branch and trampoline

`metadata_status_capture_route.S` now supplies an isolated four-byte B.W patch
at 10012100, replacing original `orr.w r3,r3,#40`. It branches to an eight-byte
literal-PC veneer at 10017ff0, then to the flash route at 1402f100. This near
slot follows the completion veneer at 10017fe8; it is not allocated in an
installed image. The route saves r0–r7/r12/LR and APSR flags, aligns its stack,
obtains the independently saved identity through an attribution provider, and
calls capture only when that provider returns exactly 1. It restores state,
reproduces the original ORR and resumes at 10012104 for the original store.

The provider is explicitly a harness destination (10001061), not production
firmware: `int(original, serial_out, epoch_out)`. It must eventually establish
attribution under continuous exclusion, and cannot simply read whichever
submission currently occupies the slot. The unmasked-entry test is deliberately
invalid admission; capture rejects it. No host command exposes this permission.

The first real branch test found that B.W back to distant stock code produced
a linker thunk that clobbered r12 *after* register restoration. A literal PC
load now implements the return without that clobber. The final deterministic
sections are patch 4, veneer 8, capture 164 and route **78 bytes**, including
the provider-call thunk. The route fits at 1402f100..1402f14e.

`test_metadata_status_capture_route.py` executes the actual patched instruction,
veneer, route, capture and stock continuation without redirecting those paths
in Python. Only the attribution provider is a spy, deliberately clobbering
caller-saved registers and flags. Tests verify all r0–r12/LR values (except the
intended r3 ORR), NZCVQ flags, SP/PRIMASK, exact stock descriptor store, record
contents, both stack alignments and rejected proof/identity/replay conditions.
Measured additional stack is 68/72 bytes when capture is called, 48/52 without
it, excluding a real provider's future stack cost. Route plus standalone capture
tests pass **111 cases**. IRQ registration, hardware proof, complete candidate
allocation and image packaging remain open. No hardware accessed.

### Far-return audit of the completion route

The completion route also used a far B.W back to stock 10012f22 after restoring
registers (or returning from the legacy callback). It now uses a shared literal
PC load, preserving restored r12 on COMPLETE and the callback's returned r12
on LEGACY. The compiled route shrinks from 126 to **120 bytes** by removing the
return thunk. Unlike the pre-mutation IRQ site, the original completion callback
ABI already permits r12 clobbering; this is a stricter continuation invariant,
not evidence that the previous route caused a functional failure.

The cancellation initializer/worker exits are distinct function-ABI transfers
with r12 caller-clobbered; their preserved identity is explicitly r2/r3 and
already tested across C calls, sleep and far exits. They were not changed.
`test_metadata_completion_arm.py` now seeds r12 at the stock patch boundary and
checks it at the actual stock continuation. The legacy callback spy deliberately
changes r12, and that returned value must survive the route. Other stack,
mask, identity and bounded-worker checks remain active. With the status-capture
route suite, **1392 passed, 1536 skipped**. No hardware accessed.

### Combined lifecycle build (not installable)

`bash tools/build_ahb_state_probe.sh --with-spifi-metadata-lifecycle` now links
the existing monitor/metadata/SPIFI-flush build together with the completion
decision/route, cancellation initializer/worker/retirement adapter, original
status capture/route, both stock-site patches and both near veneers. It reserves
the 12-byte status record at 2000d480 as actual zero-initialized link output,
rather than merely giving an external symbol that address.

The thirteen new extracted sections total **2244 bytes**, including patches,
veneers and state. Flash additions occupy their tested addresses e300, e600,
e700, ea00, eb00, ec00, f000 and f100 within the 1402xxxx window, ending at
1402f14e. Near veneers occupy 10017fe8..10017ff8. The original-status record
requires the SPIFI-flush variant; linker assertions reject its use without
that reclaimed interval. Full-link size matches all isolated section sizes.

`test_metadata_lifecycle_combined.py` builds a baseline and two combined
variants, verifies every pre-existing extracted binary is byte-identical,
compares deterministic new outputs, checks expected section addresses/sizes,
zero initialization, absence of relocations/undefined symbols and non-overlap
of all nonempty PROGBITS ranges. **1 test passed in 60.53 seconds**.

Crucially, symbol resolution is not implementation: the combined ELF still
binds attribution to harness address 10001061 and the cancellation terminal
to harness address 10001021. Tests explicitly assert these unresolved behavioral
obligations remain visible. The retirement adapter is present but is not called
by that terminal, and no production attribution provider is present. The build
does not apply PRIME corrections to a stock image, register callbacks, replace
the task loop, or create an installable envelope. Those tasks and independent
hardware exclusion/recovery proof remain open. No hardware accessed.

### Execution coverage of the combined-link bytes

The combined lifecycle test now runs the existing ARM behavioral checks on
the actual extracted combined-link sections, rather than inferring behavior
from equal section sizes. One baseline and two deterministic combined builds
are shared by four tests: fit/layout, 960 completion/cancellation-worker
scenarios, 48 patched capture-route scenarios, and 20 retirement-admission
scenarios. **4 pytest tests passed in 66.57 seconds**, encompassing those 1028
instruction-execution scenarios plus layout/build checks.

The completion matrix covers all sixteen request/state faults, five controller
models, three historical observer results, both alignments and both mask
states. It verifies actual stock continuation versus cancellation handoff,
saved event identity across modeled sleep, bounded flush work, status validation,
register preservation and unchanged owned submission state. Capture tests
retain the attribution stub; retirement tests retain fixture-owned independent
quiescence. These are separate emulator scenarios using one combined build,
not a fully connected capture-to-retirement production scheduler.

This removes separate-link behavior as an untested assumption. It does not
resolve the attribution/terminal stubs, live task-loop integration, image
installation or physical hardware proof. No hardware accessed.

### Atomic cancellation finish and private-state reuse

`firmware/tt-metadata-cancel-finish.h` combines the existing guarded retirement
with clearing only that transfer's flush attempt, observer and original-status
record. It must replace a separate retirement call, not follow one after the
identity has already been released. It accepts an empty original-status record
for cancellation without capture, or a nonempty record with the same owner as
the flush attempt. A foreign/malformed record vetoes retirement and reuse.
The existing independently proven quiescence requirement remains unchanged.

On success, submission/event retirement and private-state clearing happen under
one caller-held guard. Publication generation, submission/event serial counters,
queued events and failure flags are not reset. No descriptor or hardware write
is introduced. The older retirement-only helper remains unchanged for callers
that intentionally retain diagnostic state.

`metadata_cancel_finish_test.c` exercises three consecutive cancellation/reuse
cycles with captured error status and with missing capture, preserving a newer
queued event each time. It also tests wrong record owner/epoch, malformed record,
false/truthy quiescence and replay. Identity counters increase across cycles;
no counter is restarted. Native finish, cancellation-chain and status suites
passed **3 pytest tests** with warnings-as-errors and undefined-behavior
sanitizer. The flush completion/quiescence in this test are fixture-owned;
no new hardware proof is claimed. ARM finish integration and the production
terminal remain open. No hardware accessed.

### Atomic finish connected to the ARM adapter

The existing cancellation retirement adapter now calls atomic finish, clearing
the owned flush attempt, observer and original-status record under the same
interrupt guard as retirement. Missing capture is accepted for cancellation;
foreign or malformed records reject without releasing identity or clearing
private state. The external exclusion prerequisite has not been weakened.

The first ARM link caught compiler-generated `__aeabi_memclr4` calls from
aggregate clearing. Bounded volatile byte stores remove that runtime dependency.
Two deterministic isolated builds now produce **784 bytes**, 96 more than the
retirement-only adapter, fitting 1402ec00..1402ef10 before the f000 capture code.
Forty-six ARM scenarios cover both captured and absent status plus admission,
hardware veto and foreign-record faults. They verify private-state clearing only
on success, rejection preservation, guarded state writes, no MMIO writes and
preserved SP/mask. Native tests additionally exercise three consecutive reuse
cycles without resetting identity counters.

The combined-link matrix now executes these 46 finish scenarios alongside 960
completion and 48 capture scenarios: **1054 ARM scenarios**. Deterministic layout
and unchanged baseline-section checks pass; the thirteen added sections total
2340 bytes. Combined build/execution plus native finish, cancellation-chain and
status suites passed **7 pytest tests in 66.31 seconds**; isolated ARM finish
passed 46 tests. The production terminal and attribution provider remain harness
bindings, not installed code. No device, SD or flash access occurred. Next work
is real caller/exclusion integration, not another cleanup-policy implementation.
