# Reader result wire codec (offline, no command assignment)

## Completed-flush to pending-capture ownership stage (2026-08-31)

`firmware/tt-reader-flush-capture.h` binds the pending-completion stage to a
private completed flush attempt: DONE result, issued command, valid direction,
exact current cancellation epoch and unexpired original deadline are required.
It forwards the saved submission token, never the identity freshly occupying
the slot. Zero remaining steps is accepted because the last permitted flush
step can succeed. Independent quiescence/attribution remains mandatory; DONE
alone does not supply it. All inputs must be sampled under common exclusion.

Native integration tests exercise both directions through begin, flush, pending
capture, event claim/resolve and separately authorized retirement. They check
expired/wrapped deadlines, epoch mismatch, unissued/failed attempts, no pending
bit (no release), acknowledgement failure retaining published ownership,
replacement serial rejection, and completion publication during a flush yield
with queued or already-claimed events. Already-DONE submissions are rejected
without MMIO or event mutation, remaining on the separate bound-event retirement
path. No automatic wake, release or attempt-storage reset is introduced.

Nine native fixtures pass with undefined-behavior sanitization. This new stage
is not yet ARM-linked or hooked; previous combined binaries are unchanged.
An actual hardware quiescence producer, task wake/retirement integration,
SRAM/loader delivery proof and live validation remain required. No device
operations occurred. Phase 6 remains incomplete.

## Cancellation-side publish-before-acknowledge core (2026-08-31)

Added native-only `tt-reader-completion-ack.h`. Under caller-owned common
exclusion, a saved exact submission token and independently established
endpoint quiescence/no-reprime, it reads ENDPTCOMPLETE once. No selected bit
returns NONE without release. A selected bit first transitions the exact ARMED
submission through existing completion publication and binds its event serial,
then issues one W1C write containing ONLY that direction's bit. It never echoes
other endpoints' bits from the sampled register. A previously bound or non-ARMED
slot rejects before I/O, avoiding duplicate publication/acknowledgement.

Read failure, queue overflow or acknowledgement failure cause sticky failure.
If publication succeeded before acknowledgement failed, its event binding and
DONE submission remain held. The caller must still arrange task notification
after publication, including that error outcome; the helper itself neither
signals nor retries. A failed capture cannot be treated as a clean abort.

This is a cancellation-side primitive, NOT a replacement installed IRQ path
or a quiescence detector. The caller must attribute the hardware bit to the
saved token and stop competing acknowledgement/PRIME paths; a CPU mask alone
does not stop DMA. The pending-bit handling must replace, not run alongside,
stock handling of that event. Passing quiescent=1 is a trusted precondition,
not permission derived from arbitrary host input or quiet sampling. No
descriptor or attempt storage is released or reset by this function.

Nine targeted native/stock-evidence tests pass. Both directions cover no
quiescence, stale token, other-endpoint-only bits, successful publication before
W1C (asserted inside the write callback), duplicate rejection, read/write failure
and full queue. The failing-write case preserves published identity and blocks
retry. This core has not been ARM-linked; its size, wake/admission adapter and
hardware precondition producer remain open. No USB/device operation occurred.
Phase 6 remains incomplete.

## Broader regression checkpoint and flush/completion interleaving (2026-08-31)

The current reader/SRAM regression selection completed with **767 passed,
298 deselected in 52.44s**:
`pytest tests/ -k 'reader or usb_gap or usb_sram or ahb_bitband'`.
This is an offline test checkpoint, not live or whole-project verification.

After that run, added native `reader_flush_completion_test.c` to exercise
completion publication between commanded-flush steps. Both endpoint directions
and both queued/claimed completion states are covered. A successful flush
leaves the submission slot, completion binding and event queue/active record
unchanged. The old transfer token still resolves after the bus epoch advances;
retirement with quiescent=0 rejects. The other endpoint's pending completion
and ownership survive retirement of the selected endpoint.

The fixture explicitly supplies independent quiescence/pending-bit evidence
before invoking the existing software retirement helper. This is NOT an
implementation or proof of the hardware evidence producer. No new retirement
permission is inferred from flush DONE. An old flush attempt also remains
non-restartable after software retirement. All seven native ownership tests
pass with the new interleaving test included; the broader count above predates
this additional test and was not relabeled as a newer full-suite run.

Next implementation boundary: an exact-owner cancellation retirement path
must establish controller quiescence and reconcile pending completion bits
and queued/claimed event bindings under common exclusion before releasing a
slot or reusing attempt storage. The all-in-one task/IRQ integration remains
unhooked until this and installation gates are complete. No device access,
recording or firmware installation occurred in this checkpoint.

## One-shot submission-owned flush initialization (2026-08-31)

`tt_owned_flush_begin` now provides the missing native initialization contract
instead of requiring callers to fill the structure manually. Under the same
lifecycle guard used by submission operations, it accepts private zero storage,
direction, a saved exact submission token, current epoch/tick, nonzero step
budget and a duration in 1..0x7fffffff. It verifies an occupied valid submission
slot matching both serial and epoch and rejects a current epoch older than the
owner. Attempt epoch may be newer than submission epoch, allowing cancellation
of an older transfer after SETUP.

Only a fully unused attempt can be initialized. Pending, completed, failed or
partially initialized storage is rejected without changing the attempt; callers
cannot renew a timeout or silently retarget a replacement submission through
this API. Submission validity checking retains the submission module's existing
sticky-failure behavior on corrupt metadata. No MMIO, release or pending-bit
acknowledgement occurs. A future retirement/reuse mechanism must prove ownership
release before clearing attempt storage; directly zeroing an active attempt is
not permitted by this contract. Current epoch and tick must be sampled under
the caller's guard, not supplied from an untrusted host request.

Nine targeted native/ARM/combined tests pass. Native tests exercise both
directions, same-epoch replacement with a different serial, an older owner,
invalid epoch/direction/timeout/budget, wraparound tick origin, and preservation
of rejected/restarted attempts. Existing linked ARM helper bytes and layouts
are unchanged because no ARM caller invokes the new inline initializer yet.
Its future admission wrapper, ARM footprint and complete lifecycle integration
are not included in the current free-space figures. No device activity or
installation occurred; Phase 6 remains incomplete.

## Task-admitted commanded flush ARM probe (2026-08-31)

Added an isolated ARM adapter for the commanded flush state machine. It
accepts only direction 0/1, privileged thread mode and zero BASEPRI/FAULTMASK.
It preserves PRIMASK, rejects an inherited mask, and under exclusion requires
current task index below 16 and equal to registered USB task ID. Only then
does it access the fixed flush state and current epoch. On PENDING it restores
the original mask before stock sleep(1); DONE/FAILED do not sleep. Controller
reads use DMB and the selected FLUSH write uses DMB/DSB. Direct accesses have
no bus-fault recovery, and sleep return does not prove clock liveness.

Seven targeted ARM/native/cancellation-adapter tests pass in 1.27s. Repeated
builds match, no unresolved symbols or relocations remain, and masks, task/
epoch literals, restore-before-sleep order, barriers and state initialization
are checked. Code costs 398 bytes including entry and sleep veneer, with a
24-byte C frame. Separate 28-byte zero state has invalid timeout/budget and
therefore cannot start a flush by itself. Future initialization must bind the
attempt to the outstanding submission; no installed caller does so yet.

This remains an isolated probe, not combined firmware. Pending-completion
handling, exact submission ownership, initialization, task integration and
full stack/timing validation remain open. No device accesses or installation
occurred, and Phase 6 is not complete.

## Commanded flush sequence, distinct from quiet sampling (2026-08-31)

Rechecked local NXP UM10430 rev 3.1 sections 23.10.10.2 and 23.10.11.4--5.
The documented cancellation sequence issues FLUSH, waits for clearing, checks
endpoint status and retries if still active. The manual discourages waiting
in an ISR. A newer SETUP may arrive before an earlier control transfer ends;
old data/status descriptors must be handled before preparing the new transfer.
Completion notification alone is not success: descriptor status/residuals
must also be checked. Multiple descriptors may share a completion notification.

Added offline `tt-reader-flush.h`, a separate bounded commanded-flush state
machine. Unlike the earlier quiet-sample decision helper, even initially quiet
registers require an explicit FLUSH write. Subsequent task steps read selected
FLUSH/STAT/PRIME bits once each, retain pending while FLUSH/PRIME is set, and
retry FLUSH if status remains active. Each call issues at most one write and
three reads. Epoch, direction, deadline and step budget are bound to the attempt;
invalid admission, reported write failure, timeout and renewed activity after
DONE cause sticky failure. DONE does not release descriptors or clear pending
completion bits. Trusted callbacks must be bounded and caller scheduling must
provide progress; a stopped clock is not a real-time guarantee.

Six targeted native tests pass, including both directions, initial quiet,
pending flush, active-status retry, pending PRIME, renewed activity, deadline,
budget, write failure, epoch change and direction mismatch. This 28-byte state
and its new code are not ARM-linked. Controller ownership, pending-bit handling
and safe task scheduling still need integration. No device requests, packaging
or installation occurred; Phase 6 remains open.

## Single future EP0 callback router (2026-08-31)

The completion variant now includes `tt_probe_event_router`, a 16-byte
assembly tail router. Unsigned event codes 2/3 go exclusively to the admitted
completion ingress; every other code goes exclusively to the admitted generic
ingress, which still rejects out-of-range events. The router preserves all
argument registers, LR and SP; it changes only condition flags and control
flow. It performs no publication itself, so the completion path cannot also
fall through to generic IRQ-epoch publication.

Six targeted combined/native/registration tests pass in 7.45s. Exact CMP and
conditional branch bytes, both tail destinations, all byte event values and
32-bit boundary values are checked. Earlier extracted binary sections remain
unchanged and builds repeat deterministically. The router sits at
20003d64..20003d74, after a two-byte alignment gap, leaving 652 AHB bytes.

This supplies one future EP0 registration target but does not replace either
stock callback registration. Before activation, submission attribution and
controller ownership must be established and task claim/retirement handling
must be changed together. No device access or firmware installation occurred;
Phase 6 remains open.

## Admitted ARM completion ingress and wake (2026-08-31)

The completion variant now includes an unregistered stock-signature ingress
adapter. It requires context 100059c4, null user argument and event 2 or 3;
unprivileged thread mode is rejected, while handler mode remains privileged
regardless of interrupted thread nPRIV. The adapter preserves raw PRIMASK,
calls the existing cross-bank completion publisher under exclusion, restores
the mask with DMB, then calls the existing validated signal implementation.
Reported signal failure marks event/submission domains failed under a guard.
Publication failure still reaches signaling; no generic duplicate is posted.

A Thumb assembler alias exposes the existing signal function without changing
its code or layout. An initial compiler-level alias reordered emitted functions;
that intermediate build was not installed and was replaced by the assembler
alias. Existing isolated pump pins and combined baseline comparisons pass.

Five targeted combined/native tests pass in 7.38s; two pump/combined regressions
also passed during alias verification. Tests pin argument/mask checks, publish
and signal call destinations, failure restoration, state literals and the
cross-bank veneer. Adapter code is 142 bytes including alignment entry and
veneer; its C frame is 16 bytes. Called helper/stock frames and entry alignment
must still be included in the full stack audit.

No callback table was replaced. Hardware attribution, submission lifecycle
hooks and task retirement must be integrated before registration. The adapter
is not evidence that a completion belongs to the currently occupied hardware
descriptor. No device access or installation occurred; Phase 6 remains open.

## Completion publication coupled to wake ordering (2026-08-31)

Added offline `tt-reader-completion-post.h`. It enters the existing common
guard, publishes completion plus exact event binding, restores the inherited
mask, then signals. Publication failure also attempts signaling so the task
can observe sticky failure. Reported signal failure marks both submission and
event domains failed under a new guard. The original mask is preserved for
thread and nested-IRQ callers. This does not guarantee wake if signaling itself
fails; it preserves failure evidence without releasing owned state.

The helper never calls generic event_post and never samples IRQ-time epoch.
Doing either for this path could enqueue a duplicate completion with the wrong
generation. It reuses the pump callback structure but its epoch/wait callbacks
are not invoked. Invalid arguments are rejected before publication/signaling.

Nine targeted tests pass in 0.91s: native ownership/observer/binding/post tests,
pump tests and stock binary-wake evidence. Signal callbacks assert publication
and binding precede wake; scenarios include another direction publishing during
signal, nested masks, duplicate completion, queue overflow and signal failure.
Tests verify original submission epochs and one notification per publication.

This helper is not ARM-linked or invoked by the existing ingress. Remaining
work includes concrete admitted IRQ/task adapters, stock-signal integration,
hardware attribution and controller-lifecycle checks. No SRAM layout changed,
no device traffic occurred, and Phase 6 remains incomplete.

## Completion binding linked across SRAM banks (2026-08-31)

The optional `--with-completion` combined build places completion code in
second local SRAM and binding state in AHB. Earlier extracted sections are
byte-identical to `--with-submission`; repeated builds and equivalence to the
isolated implementation pass. Four targeted tests passed in 7.00s. Exact
ranges, hashes and remaining capacity are in PHASE6-ADDITIONAL-MEMORY.md.

The code remains unhooked. This placement leaves more AHB room for task/IRQ
admission, PRIME-time ownership and completion wake integration but does not
implement those requirements. Cross-bank caller veneers and their stack cost
must be checked when those call sites are added. No packaging, device access
or installation occurred. Phase 6 and subsequent live gates remain open.

## Completion binding ARM compilation checkpoint (2026-08-31)

`reader_completion_arm_probe.c` compiles the connected completion/event core
against the existing event and submission objects. Deterministic isolated
linking costs 618 code bytes plus eight state bytes and two alignment bytes.
External aliases are checked against a rebuilt `--with-submission` combined
variant. Projected AHB margin is only 192 bytes; see the memory investigation.

These are unhooked internal entries, requiring caller-provided exclusion and
private pointers. They contain no task admission, hardware completion
attribution, quiescence proof or wake signaling. No existing combined binary
or stock hook changed. Phase 6 remains open; no device access occurred.

Five targeted completion ARM, native ownership/binding/observer and combined
submission tests passed in 9.11s.

## Completion-to-event ownership binding core (2026-08-31)

Added offline `tt-reader-completion.h`, joining the existing submission and
event cores under one caller-owned IRQ/task guard. Eight bytes of binding
state associate one event serial per direction with the occupied DONE slot.
Publication snapshots the original submission token, queues event 2/3 with
that token's epoch, and binds the resulting event serial. It does not sample
the current epoch. A duplicate binding, invalid ownership, or queue failure
marks both domains failed; no outstanding submission is silently released.

Resolution requires the exact claimed event serial/epoch/code, matching
direction binding and occupied DONE slot. It can resolve an old epoch for
cancellation/retirement but cannot authorize hardware use. The guarded
retirement operation requires external quiescence proof, releases only the
matched submission and active event, then clears that direction's binding.
Independent release/retire helpers must not bypass this operation on bound
completions. The other direction and pending queue remain intact.

Five targeted native tests pass, including the connected sequence: submit
both directions, queue newer SETUP, publish old completions, consume SETUP,
resolve stale completion to the original token, reject wrong/duplicate tails,
retire without clearing the other direction, and force queue overflow while
retaining submission ownership. Tests use C undefined-behavior sanitization.

This new binding core is not ARM-linked yet. Hardware completion attribution,
pending-bit handling and signal-after-publication remain adapter duties. The
current generic completion ingress must be replaced for event 2/3 rather than
publishing a second, IRQ-epoch-tagged copy. Quiescence is a trusted prerequisite,
not established by this core or its tests. No device access or installation
occurred; Phase 6 remains open.

## Submission core combined-link checkpoint (2026-08-31)

The optional `--with-submission` build links the ownership tracker and observer
after the existing event-retirement section. Its code matches the standalone
ARM probe byte-for-byte and all prior extracted binary sections remain
unchanged. Shared epoch alias resolves to the actual 200023e8 object. Four
targeted tests pass, with repeatable builds and no unresolved symbols or
relocations. See PHASE6-ADDITIONAL-MEMORY.md for exact ranges and remaining
820-byte AHB budget.

These functions remain unhooked internal helpers. CPU/task admission,
quiescence and pending-completion handling, PRIME-time guard/write coupling,
completion-token handoff and task retirement still require integration.
No packaging, firmware installation or device traffic occurred; Phase 6
remains incomplete and subsequent phase gates are unchanged.

## Submission bookkeeping compiled for ARM (2026-08-31)

`reader_submission_arm_probe.c` exports reserve/arm/complete/release plus the
read-only observer for an isolated ARM fit. It binds epoch to 200023e8 and
reserves 32 zero-initialized state bytes. Code is 516 bytes with bounded
compiler-reported frames; repeated builds match exactly. The observer uses
volatile reads with DMB barriers and has no calls or explicit stores. This
does not provide bus-fault recovery or freeze peripheral state.

No public/task/IRQ admission shim or stock hook calls these functions. Trusted
callers still must establish exclusion, pointer validity, quiescence and
pending-completion attribution. The observer's QUIET result is not wired to
reserve/release. Isolated fit leaves a projected 820 AHB bytes for subsequent
integration; the combined candidate is unchanged. This is static fit evidence,
not a closed Phase 6 hardware or installation gate.

Seven targeted ARM-fit, native submission, combined-event and PRIME-provenance
tests passed in 6.52s. No device access occurred.

## Bounded submission observation filter (2026-08-31)

Added `tt-reader-submission-observe.h`, an offline read-only filter. It samples
SETUP/PRIME/FLUSH/STAT/COMPLETE twice, in that order, using ten fixed-address
reads at most and two epoch observations. Invalid direction/epoch/callbacks
or an initial epoch mismatch cause no register reads. A reported read failure
stops immediately. Activity from either pass is retained; an epoch change
returns ERROR. EP0 SETUP bit zero applies to both directions, while endpoint
registers select bit zero for OUT or bit sixteen for IN. No write callback,
poll-until-clear loop, acknowledgement, descriptor mutation or release exists.

Authoritative local reference: NXP UM10430 rev 3.1, sections 23.6.18--22,
tables 416--420, in `evidence/reference/nxp/UM10430.txt`. PRIME may be set
transiently and STAT cleared transiently by hardware re-priming. FLUSH lets
an in-flight packet finish. COMPLETE requires checking the endpoint queue to
determine transfer status. Thus this filter's QUIET result is deliberately
NOT a quiescence certificate, even with CPU interrupts disabled. Do not wire
QUIET directly into submission reserve/release as sufficient authorization.
Controller ownership, completed cancellation and pending-bit attribution
remain necessary. Reset/disconnect/controller-mode checks are not covered by
this filter either; unchanged software epoch cannot detect a pending reset IRQ.

Five targeted tests pass, including native C with undefined-behavior checks:
both directions, activity injected at each of ten read positions, read failure
at each position, final epoch change, initial mismatch, invalid admission and
unrelated endpoint bits. Tests verify exact addresses/order and callback counts.
The observer and submission core remain unlinked; no live reads, writes,
packaging or flashing occurred. Phase 6 hardware integration is still open.

## Per-direction submission ownership core (2026-08-31)

Added offline `tt-reader-submission.h`: 32-byte state with independent EP0
OUT/IN slots, a shared monotonically increasing submission serial and sticky
failure. Each slot transitions IDLE -> PREPARED -> ARMED -> DONE -> IDLE.
Reservation precedes descriptor mutation, requires caller-supplied quiescence
evidence and preserves the submission epoch. Arming checks the exact token and
current epoch immediately before PRIME; a changed epoch retains the reservation
for explicit cancellation. Completion snapshots the stored submission identity,
never substitutes IRQ-time epoch, and requires ARMED. Duplicate, ownerless or
pre-PRIME completion fails persistently without releasing either slot.

Release checks the exact token plus caller-supplied quiescence evidence.
It can release a cancelled PREPARED/ARMED reservation or processed DONE record,
including one invalidated by a later epoch. It never releases the other
direction or accepts an older same-epoch submission token. Serial exhaustion
does not wrap; malformed slot metadata fails persistently.

Six targeted tests pass using native C with undefined-behavior sanitization
and existing provenance/queue/pump tests. Coverage includes both directions,
same-epoch resubmission, generation change during preparation, repeated arm,
completion before arm, duplicate completion, explicit cancellation, stale
release, invalid directions/epochs/evidence and serial exhaustion.

This core contains no MMIO or synchronization and is not linked into the
candidate. The quiescent argument is a trusted-input contract, NOT a hardware
proof or user-supplied permission. Integration must establish it with bounded
controller observations and pending-completion handling, serialize operations,
arm and write PRIME in one guard, and preserve completion tokens until task
retirement. Untagged late hardware bits remain a separate attribution problem.
No device accesses, firmware installation or Phase 6 gate completion occurred.

## Submission identity must precede PRIME (2026-08-31)

New full raw export `reader-transfer-prime-raw.txt` covers 10011f58..10012028.
Both transfer wrappers call descriptor builder 10011a74 (at 10011f6c and
10011fec), then issue ENDPTPRIME stores at 10011f8e and 10012004. Context is
retained in r5, endpoint encoding in r4, and selected endpoint bitmask in r6.
The first wrapper records the programmed OUT count before PRIME; the second
does not. Both may then poll PRIME without a bound before returning.

These boundaries exclude two incomplete approaches: recording submission
identity only after the wrapper returns permits completion before publication;
capturing an epoch only at wrapper entry permits reset/SETUP between descriptor
construction and PRIME. The needed integration is an entry identity plus a
final generation/ownership recheck, ownership publication and PRIME write in
one common exclusion interval. Do not extend that interval over the stock
builder or post-PRIME unbounded polling. Changing or aborting descriptor state
still needs a separately proven cancellation path.

The existing completion callback arguments carry event code, not a unique
submission identity. IRQ-time epoch tagging can mislabel an old completion
as new. A submission record must retain the PRIME-time epoch and distinguish
successive submissions within the same SETUP generation. Late pending hardware
completion bits also require explicit handling before descriptor reuse; a
software serial alone cannot identify which transfer raised an untagged bit.

Five targeted tests pass, pinning both builder calls, PRIME stores, register
preservation, post-PRIME waits/returns and completion arguments. Counterexample
models distinguish completion-time versus submission-time epochs and show why
same-epoch resubmissions need distinct identity. These models establish missing
conditions, not a working ownership protocol. No hook was changed or installed,
and no device requests were issued. This narrows the remaining Phase 6 work to
the two submission boundaries, pending-completion handling and task handoff.

## Complete task-local event control-flow audit (2026-08-31)

Exported the full stock task range 10012800..10012f70 to
`evidence/derived/firmware/phase6/reader-task-complete-raw.txt`. The new
`test_reader_task_control_flow.py` checks decoded instruction bytes against
the SHA-pinned stock loader mapping, resolves all three TBH tables using
pinned upper-bound checks (7, 12 and 6 entries), and explores each of the
seven event entry points. Unhandled returns/computed branches, missing
instruction targets and exits outside the event-body range fail the check.

Each event's reachable task-local nodes have a route to common tail
10012f64, and no explored normal branch goes directly to the wait loop or
outside the event body. Reachable instruction/call-site counts per event:
1: 520/26; 2: 50/6; 3: 37/4; 4: 32/3; 5: 1/0; 6: 5/1; 7: 4/1.
Counts include the common tail as one terminal node. Event 5 enters that
tail directly. The tail's pinned bytes clear mailbox busy then branch to
1001280c. This supports one future retirement interception at the common
tail, paired with replacing claim/wait and producer handling.

This is a conservative task-local graph with conditional branches explored
both ways and calls treated as returning. Reachability of the tail is not
termination, bounded time, callback integrity or hardware-transfer safety;
loops and blocking/nonreturning callees remain possible. No stock instruction
was patched, and no device access or firmware installation occurred.

Targeted control-flow, mailbox handoff, stack, NAK and reset regression run:
**13 passed in 0.15s**. Phase 6 integration and live gates remain open.

## Preserve private claim across next-event retries (2026-08-31)

Integration review found that `tt_event_next_step` zeroed its output before
checking for an existing active claim. When the caller reused its private
record, PENDING therefore destroyed the token required by exact retirement.
The output is now changed only by a successful claim or the EMPTY path.
PENDING and pre-claim errors preserve it. This preservation is not dispatch
authority: callers must still branch on the returned status and check current
generation/transfer ownership before hardware use. A wait failure occurs
after EMPTY and therefore retains the cleared output, not an active record.

Native tests now run the actual pump and retirement helpers together: claim,
enqueue another event, retry while busy, change reset generation, retry again,
retire the stale active claim, then claim and retire the next stale event.
Separate cases preserve the private record through queue failure and an
invalid outer mask. Four targeted tests pass, including ARM pins showing the
PENDING return without output stores and the clear only on EMPTY before wait.
This corrects the earlier tests that expected PENDING to zero the record.

The compiled pump shrinks by four bytes; downstream section addresses and
absolute references were rechecked. No stock hooks were activated and no
packaging or device traffic occurred. Phase 6 integration and live gates
remain open.

After the claim-preservation correction, the selected reader suite reports
**713 passed, 301 deselected in 26.69s** (`pytest -q -p no:cacheprovider
tests/ -k reader`). These remain offline checks, not device validation.

## Exact-claim task retirement adapter (2026-08-31)

`tt_events_retire` requires a private nonaliasing event record and the common
guard. Serial, epoch and code must be valid and match the detached active
record. Success clears only that active record and private copy; pending
queue bytes, indices, count and serial allocator are untouched. A changed
current bus epoch does not prevent software retirement of stale work. No
descriptor, buffer, endpoint or DMA ownership is released by this operation.
Duplicate/mismatched tails fail without changing a valid queue or the supplied
record. Invalid queue metadata retains the existing sticky-failure behavior.

The linked ARM adapter admits only context 100059c4 and private record address
10004e5c reserved by the unhooked task-entry wrapper. It rejects handler or
unprivileged mode, BASEPRI/FAULTMASK, and an already-set PRIMASK. Under one
saved-mask guard it validates current task index <16 and equality to USB task
ID, then validates and retires the record. All guarded exits restore the
original mask with DMB. Fixed private-address admission still depends on
installing the reservation wrapper before this adapter can be called.

Seven targeted tests pass. Native tests cover pending counts zero through
eight, replacement generations, mutations of each claim field, duplicate
tails, arrivals after retirement, newer active claims and sticky failure.
Combined tests pin guard/restore, fixed addresses, task check ordering, exact
success stores and absence of callees, with deterministic binaries and earlier
sections unchanged. This is offline race modeling/static checking, not live
execution. No stock task-tail patch, producer registration, packaging or
installation occurred. Phase 6 still needs connected claim/tail scheduling,
SETUP/descriptor provenance and bounded cancellation before live activation.

## Boot event identity without SETUP authority (2026-08-31)

The event-pump build now compiles its SETUP helper with
`TT_SETUP_BOOT_EPOCH=1` and initializes the loadable epoch to one. This is a
reserved boot-only notification identity. `tt_setup_matches` rejects every
capture at or below that configured boot value, as well as UINT32_MAX.
Consequently queue admission no longer fails solely because an event precedes
the first SETUP, but a fabricated generation-one capture or an otherwise
coherent copy at generation one still cannot authorize a reader request.
The first SETUP/reset observation advances to two; capture still requires
the existing copy length, pending-bit, generation and payload checks.

Legacy build variants retain zero initialization and their original capture
semantics. There is no runtime reinitialization, dropped-event shortcut or
fallback to stock mailbox behavior. Reset/replacement advances invalidate old
records; exhaustion remains terminal. A stale boot record still requires
explicit retirement in the future task loop. Event identity is not descriptor
ownership, and this change does not by itself make any queued event safe to
dispatch into stock code.

Five targeted tests pass: native boot admission/capture rejection/advance/
exhaustion checks, legacy epoch tests, deterministic combined builds, stock
observer variant regressions and pump behavior. The complete combined delta
is pinned: state byte 200023e8 changes 00 to 01; AHB code offsets
2944/2948/3122/3126 change 01/03/65/03 to 02/04/a5/04. Those instructions are
the capture-commit and capture-match unsigned range checks. No section sizes,
addresses, other extracted bytes or hook assignments changed. Nothing was
packaged or installed. Producer/claim/tail integration and hardware-transfer
provenance remain open Phase 6 gates.

Full selected reader regression run after this correction:
`pytest -q -p no:cacheprovider tests/ -k reader` reported **713 passed,
301 deselected in 26.82s**. These are offline tests, not live device evidence.

## Private event storage outside the stock frame (2026-08-31)

`tt_probe_event_frame_entry` is a new unhooked task-entry candidate. It
subtracts 16 from SP, saves original LR at SP+12, calls stock task 10012801
through a linker veneer, and restores LR/SP if the stock task returns.
At the pinned initial SP 10004e6c, future event storage would be
10004e5c..10004e68 and saved LR 10004e68..10004e6c. The stock prologue then
allocates its unchanged 64-byte frame at 10004e1c..10004e5c. No stock local
offset is rewritten, and the wrapper does not initialize or consume events.

Constructor xPSR 21000000 has its exception-frame alignment-word flag clear;
the existing context restore and constructor evidence underpin this initial
SP calculation. Interval tests check non-overlap and current task-adapter
output admission, while combined-build tests pin actual reserve/save/call/
restore instructions and the stock Thumb destination. This does not prove
that every stock descendant respects its frame, or establish live margin.
The extra persistent 16 bytes must be included in the final stack audit.

Ten targeted tests pass. Constructor registration still points to the stock
task: this wrapper is not invoked. Activation must install producer, claim,
tail retirement and transfer-provenance handling together; initial epoch-zero
handling and stale-event policy remain unresolved. No USB traffic, packaging
or flashing occurred. Phase 6 remains incomplete.

Broader offline regression run after this change:
`pytest -q -p no:cacheprovider tests/ -k reader` reported **712 passed,
301 deselected in 26.29s**. This includes repeated parameterized models and
static checks; it is not 712 independent hardware validations.

## Task-side event admission adapter (2026-08-31)

`tt_probe_event_task` binds event consumption to context 100059c4 and the
internal epoch at 200023e8. It requires an aligned 12-byte output wholly
within the USB task stack (10004b6c..10004e6c), privileged thread mode,
and zero BASEPRI/FAULTMASK. It rejects an already-set PRIMASK, restoring
the original mask. Under its guard, current task index at 10007744 must
be below 16 and equal the registered USB task ID at 10004b5c. Only then
does it tail-forward to the existing guarded event pump.

The linked adapter occupies 152 bytes at 20003918..200039b0. Five targeted
tests pass, including instruction/literal/branch pins, output-range models,
stock-stack checks and native pump tests. No stock task hook calls it yet.
Stack-range admission does not prove separation from live stack locals:
the future hook must reserve a private 12-byte output area. Task claim and
tail completion must be changed together; transfer provenance and guarded
epoch checks at hardware use remain required. Initial epoch-zero activation
also remains unresolved. Phase 6 is not complete; no device access occurred.

## Stock-signature notification ingress adapter (2026-08-31)

`tt_probe_event_ingress_entry` now accepts the recovered callback ABI:
context/event/user in r0/r1/r2. The aligned C adapter compares context with
100059c4, requires user zero and event1..7, and rejects unprivileged thread
mode. Handler mode remains allowed even when interrupted thread nPRIV is set.
Invalid arguments return zero without dereferencing supplied pointers or
publishing queue work. Valid calls tail-forward event plus the linker-bound
internal epoch address to the real event-post adapter.

The linker alias is tied to the beginning of `.setup_epoch`, not supplied by
the callback. Tests verify equality with the actual four-byte epoch object,
all scalar/mode checks, fixed literals, alignment and the exact pump tail-call.
Four targeted tests pass with repeated combined builds and unchanged previous
binary sections. Added size is 76 bytes; C frame is zero. See the memory
investigation for remaining AHB space. Registration replacement remains absent:
task claim/tail ownership and transfer provenance must be connected together.
An initial epoch zero still fails queue publication, so activation must occur
only under the established epoch lifecycle. No device access or installation.

## Endpoint callback binding audited (2026-08-31)

Raw endpoint API inspection pins registration 1001311c: index is twice the
low endpoint nibble plus direction bit7, accepted only for indices 0..11.
Callback/user slots are table+40+4*index and table+70+4*index. The two EP0
registrations use the same 100126c5 callback and user argument zero; other
endpoints occupy different slots. This supplies concrete context/event/user
argument expectations for the future stock-signature ingress adapter.

The exported control entry at 1001321c tail-forwards to 100125d4's register
operations, not directly to mailbox publication. Events6/7 producers were not
found in the inspected endpoint API or IRQ-middle ranges; absence there does
not prove them unreachable. They remain supported in the candidate queue.
Do not broaden the callback replacement to other endpoints based on this map.

New exports reader-endpoint-api-raw.txt and reader-irq-middle-raw.txt preserve
the inspected ranges. Four targeted tests pass, pinning registration byte
sequences and all 256 endpoint-encoding index calculations, plus NAK and
feature-path regressions. This is not proof against later runtime callback
table replacement. No device access or firmware changes occurred.

## Feature-request lead for events6/7 eliminated (2026-08-31)

The ordinary feature-request path does not explain the event6/7 producers.
Task paths at 1001291c/22 pass false/true directly to 100126f0. For endpoint
recipient, the helper requires configured state, a nonzero enabled endpoint
and feature selector zero. Its set path directly calls stall helper 10011e94;
its clear path checks context+b0, otherwise directly calls 10011eb8 and clears
the corresponding context+ac bit. It does not publish a mailbox event. EP0
is rejected by the nonzero-endpoint test, so do not relabel this as the source
of task event6/7 simply because their consumers use the same helper.

New raw exports reader-control-feature-events-raw.txt and
reader-control-task-middle-raw.txt preserve this path. Five targeted tests
pass, pinning branch targets, argument selection and eligibility checks, with
NAK/reset regressions. A byte-pattern scan found no Thumb MOVS r1,#6/#7 in
100118e4..100138e4; this does not exclude computed arguments, other instruction
encodings or indirect producers. Events6/7 producer coverage remains open.
No hardware accesses or firmware changes occurred.

## Remaining event meanings narrowed (2026-08-31)

IRQ 100123a0 tests USBSTS bit16, reads ENDPTNAK (+178) AND ENDPTNAKEN
(+17c), and emits event4 for EP0 RX bit0 or event5 for EP0 TX bit16. Local
NXP UM10430 sections 23.6.13/14, Tables 408/409 identify these as endpoint
NAK notifications, not transfer completions. IRQ 100124f2 acknowledges the
sampled NAK bits regardless of whether callback publication succeeded.
Event4's task body can prime OUT data; event5 jumps directly to task-tail
release. Thus their arrival/repetition cannot be treated as completed packets.

Task events6/7 call 10011eb8 with endpoint arguments 0/80 respectively,
clearing RX/TX stall bits in ENDPTCTRL0. The stock helper also writes bits
6/22; their meaning for EP0 is not inferred from the separate EP1+ register
tables. Producers of events6/7 remain untraced. Do not claim full producer
coverage or remove these events because this subset of IRQ paths lacks them.

Eight targeted tests pass: new stock byte pins cover NAK status/enable masking,
exact event4/5 callback arguments, unconditional acknowledgement, event5's
no-op dispatch path and the event6/7 consumers; reset and wake evidence remain
passing. This further constrains hook integration but does not wire it. Queue
overflow remains possible under repeated NAKs and must surface explicit failure;
capacity has not been validated under live traffic. No firmware bytes changed,
device accessed or installation performed.

## Reader-wide regression checkpoint (2026-08-31)

After combining the event pump, the broader reader selection passed:

```
/tmp/line6-tt-pytest.2lRt3r/bin/python -m pytest -q -p no:cacheprovider tests/ -k reader
707 passed, 301 deselected in 25.75s
```

This extends the earlier targeted checks across the reader's native models,
stock byte evidence, alignment cases, stack auditing and offline build variants.
Many parametrized cases are ABI/alignment models; 707 is not a count of device
tests or independently validated requirements. The deselected tests were not
run at this checkpoint. No USB transaction, firmware installation or live
audio/recovery validation was performed.

The checkpoint found no regression requiring rollback of the combined event
layout. Next work remains stock task/IRQ attachment: bind epoch/output storage,
validate execution context, intercept producer publication, and replace both
claim and tail ownership together. Do not install a producer-only or wait-only
hook: the documented dropped-event/replayed-selector counterexamples still
apply to those partial integrations. Queue metadata also does not establish
SETUP-byte or descriptor provenance; those must be bound at transfer lifecycle
boundaries before the reader can admit a request. Phase 6 is not complete.

## Event pump combined without hook changes (2026-08-31)

The new `--with-event-pump` variant links notification code and zero state
alongside the reader and cancellation adapter. It retains every earlier
binary section byte-for-byte. The pump's 688 bytes exactly match its isolated
ARM probe, with 124 bytes of initialized state and 1844 AHB bytes left. Four
targeted tests pass; exact placement is in PHASE6-ADDITIONAL-MEMORY.md.

There is still no stock IRQ producer or USB-task-loop call to this pump.
Task admission and private epoch/output binding, event-specific snapshot
ownership, atomic callback publication, stale-event retirement and replacing
the stock mailbox tail remain required before installation. Additional code
and state sections are extracted but not packaged. No device requests or
firmware installation occurred; Phase 6 remains incomplete.

## Concrete event-pump ARM probe (2026-08-31)

The isolated pump now includes raw PRIMASK/barrier callbacks, a volatile epoch
reader, fixed semaphore 10004b60 adapters and three SP-aligning entry wrappers
for post/next/finish. Signal calls stock 100165ce and wait calls 1001657a;
both translate stock return zero to boolean success. Signal validates the
16-record scheduler list before stock traversal and retains one interrupt
guard across validation and use. This does not protect against NMI/DMA writers
or prove task semantics or scheduler latency.

At candidate address 200035a0, code plus veneers is 688 bytes; 124 explicit
zero PROGBITS state bytes occupy 20003850..200038cc. This would leave 1844
bytes to the bank end. It is an isolated linker result, not yet combined with
the reader/cancellation ELF or deliverable firmware. No unresolved symbols or
relocations remain; repeated builds match. Native/model and ARM tests total
nine passing tests, including instruction pins for alignment, signal guard,
exact stock targets, semaphore literal and return-code conversion.

Compiler frames: post 24, next 24, finish 16, signal callback 24, wait callback
8, validation helper 0. They exclude stock callees and upstream/exception
frames. Entry wrappers require up to 12 bytes each. Privileged/task/mask
admission, valid epoch/output pointers and correct producer lifecycle remain
caller requirements; these wrappers are not safe public USB entry points.
No IRQ/task hook was attached, firmware packaged or device accessed.

## Guarded notification pump (2026-08-31)

`tt-reader-event-pump.h` connects notification ownership to trusted guard,
epoch, signal and wait callbacks. Posting captures epoch and publishes under
the guard, then signals after restoring the prior mask. It signals even on
overflow so a waiting task can see sticky failure. Reported signal failure
marks failure under the guard; it cannot itself guarantee that task wakes.

Task next-step rejects an outer interrupt mask, claims under the guard and
returns distinct DISPATCH/STALE/PENDING/ERROR outcomes. An empty queue restores
the guard before waiting and always returns RETRY after a successful wake:
only a later claim can supply an event. Existing active work returns PENDING
without entering the stock event wait. STALE retains its serial for explicit
retirement; neither it nor RETRY authorizes old stock dispatch. Even DISPATCH
requires epoch/ownership revalidation at actual hardware use after guard exit.

Ten targeted tests pass, with trap-mode UBSan on native queue/pump tests.
The new test injects publication at wait entry, verifies output clearing after
redundant wakes, preserves active claims across new arrivals, detects stale
epochs, checks masked task entry and nested IRQ publication, wakes on overflow,
and exercises signal/wait failures. Existing wake/interleaving and queue tests
also pass. Callbacks remain trusted and outputs must be private/nonaliasing.

No stock callbacks are wired yet. ARM placement, concrete semaphore return-code
adapters, bounded scheduler-list validation, pre-prime/abort transfer identity,
IRQ producer coverage and the replacement task-tail hook remain integration
work. Epoch-tagged notification metadata is not a copy of hardware SETUP bytes
or DMA state. Current firmware sizes are unchanged; no device requests,
packaging or installation occurred. Phase 6 remains incomplete.

## USB wake semaphore is a binary latch (2026-08-31)

Constructor 10013004..14 passes initial count zero and maximum one through
10084460's r1/r2 swap to 10016564. Object 10004b60 therefore has count at +0
and maximum 1 at +4. Signal 100165ce wakes the first matching task directly;
with no waiter it increments count and caps it at maximum. Wait 1001657a
checks/decrements count under its interrupt guard or installs the semaphore
as the task's wait object before releasing that guard. This is not one
retained token per event; multiple signals without a waiter coalesce.

Consequent task integration rule: the software queue, not semaphore count,
decides whether to dispatch. Drain queued work without waiting per item. Only
after a guarded EMPTY result may the task release its guard and call stock
wait; after every return it must recheck the queue. An arrival between the
empty check and wait is retained by the binary signal, or directly wakes an
already waiting task. A residual/coalesced wake with an empty queue authorizes
no dispatch. Pending cancellation retains its active claim and uses timed
re-entry, not the normal semaphore wait.

`test_reader_event_wake.py` pins constructor/argument mapping, initialization,
saturating signal, direct wake and guarded wait against the stock image.
Models exercise bursts 1..8, arrivals on either side of empty-check/wait and
redundant wakes. Nine targeted tests pass with notification-ownership and
stock handoff counterexamples. The model assumes a functioning scheduler,
atomic guarded queue operations and publish-before-signal; actual callback
wiring and task-list integrity/liveness remain unproved. No firmware bytes,
device state or installation artifacts were changed.

## Detached notification ownership core (2026-08-31)

`tt-reader-events.h` implements an eight-entry notification FIFO plus a separate
active-dispatch record. Each event holds a monotonically allocated serial,
captured epoch and stock event code (1..7). Claiming moves an event into the
active record, freeing queue capacity for arrivals during cancellation sleep.
Finishing requires that exact active serial and does not touch queued records;
an old task tail cannot release a newer claim. Empty/BUSY/FAILED are distinct
from TAKEN, so an empty queue does not publish a stale event selector.

Overflow and serial exhaustion are sticky failure, not silent overwrite or
wrap. Failure invalidates current-work checks and forbids further claiming.
Epoch matching detects replacement/reset invalidation; finish retires software
work only, not DMA ownership. There is intentionally no reset/reinitialize API
for a live queue. All calls require common IRQ/task exclusion and trusted,
nonaliasing caller output storage. Notification storage is 124 bytes.

Seven targeted tests pass with trap-mode UBSan for native ownership tests.
Coverage includes 100 FIFO wrap cycles with eight arrivals during an active
claim, stale releases against every next claim, replacement epochs, overflow
without queue/active overwrite, exhausted serials, invalid events/epochs,
corrupt queue bounds and null arguments. Existing stock handoff-counterexample
and synchronous-reset evidence tests also pass.

This core is not ARM-linked or installed. It does NOT preserve hardware SETUP
bytes, descriptor identity or every possible burst; eight entries are a bounded
candidate, not measured sufficient capacity. Stock callback interception,
atomic publish-and-wake, semaphore consumption, task-tail replacement, epoch
sampling at enqueue and controlled overflow recovery still require integration.
The stock semaphore must not be treated as one token per queued event without
verifying its binary/counting semantics; task sleep must preserve its active
claim and return to pending work before claiming another event. Reset remains
IRQ-side invalidation, not a synthesized event-4 notification. Existing firmware
sizes are unchanged, and no device traffic or packaging occurred.

## Additional interrupt-mask admission (2026-08-31)

PRIMASK restoration alone does not establish that scheduling exceptions can
run. Arm's CMSIS Core Register Access reference states that nonzero BASEPRI
blocks exceptions at the specified or lower priority, while FAULTMASK blocks
all exceptions except NMI:
https://arm-software.github.io/CMSIS_6/main/Core/group__Core__Register__gr.html
(accessed 2026-08-31). Therefore the cancellation adapter now conservatively
requires both zero, after privileged-thread admission and before guarding or
accessing state/MMIO. It never clears a caller's mask to force a sleep.

Generated instruction pins verify both MRS reads, their combined nonzero
rejection branch and its state-preserving return. Five targeted tests pass,
including repeated standalone/combined builds, unchanged prior code sections,
stack subtotal and wake/core regressions. Code grows by 12 bytes; C stack is
unchanged. This checks entry masks, not persistent clock progress or arbitrary
later corruption by another handler. Event ownership/task integration and
live liveness remain open. No packaging, USB access or installation occurred.

## Cancellation caller requirements enforced in ARM (2026-08-31)

The adapter now checks IPSR==0 and CONTROL.nPRIV==0 before task-state or MMIO
access. It also rejects a null epoch pointer. Under saved PRIMASK, before
dereferencing the epoch, it reads stock current-task index 10007744 and the
USB task ID saved at 10004b5c; index must be <16 and equal that ID. Failure
supplies invalid generation zero to the cancellation step, producing sticky
failure without USB access or sleep. Handler/unprivileged rejection does not
mutate task-owned state. Non-null pointers still require trusted valid storage.

Tests pin the complete generated admission instructions and rejection branches,
the fixed task-ID literals, mask restoration and sleep call. Six targeted tests
pass, including repeated combined builds and stock USB task registration/frame
evidence. The adapter grows 338 to 386 bytes but retains its 24-byte C frame.
See PHASE6-ADDITIONAL-MEMORY.md for moved cancellation state and remaining space.
These checks do not prove the task table cannot be corrupted or solve mailbox
ownership; no task hook, packaging or live installation was performed.

## Stock sleep subtree stack verified (2026-08-31)

`stock_sleep_stack.py` verifies the stock image SHA, timed-sleep body segments,
all five call/tail targets and complete frameless helper instruction bodies.
Sleep 100168ac saves four registers (16 bytes); mask save/restore, current-task
lookup and tick accessor allocate no stack. Its frame is popped before the
tail branch to the frameless PendSV request at 1000929c. The verified stock
subtree therefore contributes 16 bytes, excluding exceptions and callers.

The compiled-stack auditor now resolves the actual sleep veneer address to
this verified cost. On the combined cancellation C root it reports 40 bytes
(24 C + 16 stock), with no unresolved call boundaries in that subtree. The
aligned assembly entry adds at most 12 bytes, giving 52 bytes before upstream
task frames and context/exception allowance. The report intentionally still
says complete_stack_bound=false; this does not certify task-hook placement,
interrupt nesting, available live stack or wake latency.

The current-task accessor computes 10007748 + 44 * word[10007744] without an
index check. Correct privileged task identity remains a call precondition;
stack proof must not be mistaken for pointer/ownership validation. Seven
targeted tests pass across combined ARM layout, wake evidence, stack-auditor
models and the previous kick subtree. Firmware bytes/sizes remain unchanged.
No device traffic, packaging, installation or reset occurred.

## Reset bypasses the task mailbox (2026-08-31)

Further raw disassembly establishes that reset must NOT be modeled as an
ordinary queued task event. Constructor 1001304a loads 100126a1 from literal
10013074 and calls 100130ba, which writes callback-table slot +4. The USB IRQ
tests status bit 0x40 at 10012578, calls controller reset 10011914 at 100125b6,
then directly invokes that slot at 100125c6. Callback 100126a0 changes context
fields and tail-calls 10012656 with phase 14, synchronously in IRQ context.

The task mailbox's event 4 instead branches to 10012e1c: it dispatches phase 4
to registered clients/vendor adapter and may prime the OUT transfer through
10011f58. Treating numeric event 4 as reset would intercept normal receive
priming and miss the actual reset callback. The seven jump-table destinations
are now byte-pinned; no semantics are inferred for remaining unnamed events.

This narrows cancellation integration: retain the existing IRQ-side epoch/
session invalidation before stock reset; never let an IRQ invoke task sleep
or mutate the task-owned cancellation state. On re-entry the task must reject
its old epoch before touching descriptors/context that reset may have rebuilt.
A queued-event priority scheme cannot substitute for this reset boundary.
The separate mailbox handoff still requires an owner token/private pending
identity so its tail cannot release a newer event. No such hook is installed.

New raw exports are reader-task-control-registration-raw.txt,
reader-task-reset-events-raw.txt and reader-irq-reset-delivery-raw.txt. Tests
pin registration, synchronous reset delivery, context-reset phase 14 and the
distinct task event-4 path against the SHA-validated image. Eight targeted
tests pass with event-handoff and wake evidence regressions. No device access,
packaging or flashing occurred; Phase 6 remains incomplete.

## Cancellation event-handoff counterexamples (2026-08-31)

Stock task/IRQ tracing rules out wiring the sleep helper into either obvious
location without a separate event-ownership design:

1. Sleeping within dispatch leaves 10004b68 busy. Callback 100126c4 returns
   zero without storing a new event or signaling 10004b60. OUT IRQ 100120e2
   then acknowledges ENDPTCOMPLETE bit 0 at 100120e8 without checking the
   callback result. IN IRQ 10012122 likewise acknowledges bit 16 at 1001212a.
   Thus the completion notification can be lost while cancellation sleeps;
   its physical descriptor state might still be observable, but the task has
   no queued notification from that completion.
2. Replacing only BL wait at 1001280e with sleep and resuming at 10012812
   reuses the old selector at 10004b58 when no new event arrived. Task tail
   10012f64 clears busy, not the selector. That would replay old dispatch.
3. Clearing busy early permits a new event to occupy the mailbox. Returning
   through the old task tail then clears the new event's busy ownership;
   another callback can overwrite its selector despite a pending signal.

`test_reader_cancel_event_handoff.py` pins authoritative firmware bytes for
the callback rejection, unconditional completion acknowledgements, task wait
and selector/tail operations. Explicit models cover 14 busy-sleep completion
cases, seven stale-selector cases and 49 early-release/overwrite cases. These
are counterexamples to proposed integrations, not simulation of the full USB
controller or proof that all stock event interleavings are understood.
Eight targeted pytest tests pass with wake, length and task-order regressions.

Next integration must retain a private pending-dispatch identity and define
exactly who owns mailbox release/consumption; sleeping must not implicitly
resume old stock dispatch or clear another event's busy bit. Replacement SETUP,
reset and overflow/coalescing require explicit priority/invalidation rules.
Existing generation checks alone detect invalidation but do not preserve a
dropped notification. No task hook was installed, no firmware was packaged,
and no device traffic occurred. Combined fit is unchanged; Phase 6 is open.

## Cancellation linked with the connected reader (2026-08-31)

New offline `--with-cancel-task` build includes the concrete aligned entry,
task helper and stock sleep veneer in the same ELF as the connected reader.
Existing sections/hooks and the previous 4092 AHB code bytes are identical;
the appended 338 bytes equal the isolated probe. A 20-byte zero-initialized
PROGBITS reservation at 20003550 provides persistent cancellation-state space
without moving existing state or code. No task uses or initializes an attempt
in it yet. Its zero timeout rejects an accidental uninitialized step.

Six targeted tests pass, including deterministic repeated combined builds,
unchanged older variants and native task-ordering checks. The new helper has
the same 24-byte C frame; this is still not a complete call-chain bound.
See PHASE6-ADDITIONAL-MEMORY.md for section totals, hashes and 2716 remaining
AHB bytes. This closes the combined-fit question, not the pre-prime/abort,
task re-entry, generation lifetime, loader or live-validation gates. No USB
requests, packaging, flashing or resets occurred.

## Concrete cancellation ARM cost probe (2026-08-31)

`reader_cancel_task_arm_probe.c` supplies raw-PRIMASK guards, volatile generation
and fixed tick reads, barrier-ordered EP0 status reads/flush writes, and the
recovered stock sleep target 100168ad. Its assembly entry aligns SP to eight
bytes while preserving the original task SP. Stock sleep has no status result;
the adapter's success means only that the call returned, not a verified wake
deadline. Bus faults and stopped-clock hangs are not caught by this adapter.

The isolated linker probe occupies 338 bytes at 200033fc..2000354e, including
the stock-call veneer. This would leave 2738 bytes to 20004000 if appended to
the current connected-reader layout without other changes. It is NOT a combined
firmware artifact: no state is allocated, and no stock task calls this entry.
The caller must be a privileged task, supply valid exclusively owned state and
a trusted IRQ-updated generation pointer, and not invoke it from an ISR.

Two builds are byte-identical with no remaining relocations. Native/model and
ARM/stock regressions total eight passing pytest tests. Generated instruction
checks pin the alignment wrapper, raw-mask restoration, fixed tick/register
literals, one-bit flush store, and interrupt restoration before sleep(1).
Compiler stack report is 24 bytes for the C function; the entry adds 8 or 12
bytes depending on incoming alignment. These exclude stock sleep and its
callees, upstream task frames and exception/context costs: no complete stack
bound is claimed. Pending-state storage, task re-entry integration, pre-prime
and abort interception, lifetime and live liveness gates remain open. Nothing
was packaged, flashed, or sent to the device.

## Cancellation task-step orchestration (2026-08-31)

`tt-reader-cancel-task.h` connects the bounded cancellation I/O step to a
trusted task guard and timed-sleep callback. It rejects entry under an outer
PRIMASK, restoring that mask without I/O or sleep. Otherwise it reads generation
and samples hardware under the guard, releases the guard, and sleeps with fixed
argument 1 only for WAIT/FLUSH. READY/FAILED never sleep. Reported sleep failure
is sticky failure. A replacement generation during sleep fails on the next
guarded step before hardware reads/writes; PENDING never authorizes dispatch.

Five targeted pytest tests pass across task orchestration, I/O, decision core
and stock wake evidence. Native orchestration checks all eight hardware flag
combinations, guard/order assertions, masked entry, generation replacement,
write/sleep failures, stopped-clock observation exhaustion when reentered,
deadline, renewed activity after READY and invalid callbacks. Native C runs
with trap-mode UBSan. These are callback-model tests, not actual ARM execution.

State must have one task owner; interrupts may change generation but must not
mutate this cancellation state. READY still requires admission-time guarded
revalidation. The sleep callback is not a watchdog: a stopped tick can prevent
return entirely. Actual stock task interception, persistent state allocation,
pre-prime/abort lifetime integration, aligned sleep adapter and hardware
liveness remain unimplemented. This helper is not yet linked into the ARM
variant, so published build sizes are unchanged. No USB traffic, firmware
packaging, installation or resets occurred. Phase 6 remains incomplete.

## Concrete normal USB layout recovered

Constructor chain 1000ba10 -> 1001316a -> 10011b74 supplies normal USB context
100059c4 (literal at 1000bafc), stores descriptor base 2000d000 at context+148
and queue-head base 2000c800 at context+14c. Endpoint indexing at 100118e4 is
2*(endpoint&15)+direction, so EP0 OUT uses descriptor index zero. The normal
OUT buffer is context+2a = 100059ee; IN buffer is context+6a = 10005a2e.
Descriptor token is at 2000d004, programmed OUT count at context+130 =
10005af4. These are fixed firmware-derived addresses, not newly observed live
pointer values. Existing historical live evidence corroborates the queue-head
base only; it does not prove the full current sampler state.

`tt-reader-usb-layout.h` supplies exact scalar pointer comparisons for context,
descriptor base, queue-head base and OUT buffer. Future sampler must compare
before dereferencing a runtime table pointer; matching does not prove hardware
ownership or descriptor lifetime. Three tests pass: all single-bit address
mutations reject, stock constructor/index instruction bytes are pinned to the
original image, and the private snapshot regression passes.

Exports `reader-usb-context-constructor.txt`, `reader-usb-context-owner.txt`
and `reader-usb-context-owner-raw.txt` retain the call chain; descriptor stores
and literals are in `reader-usb-lowlevel-raw.txt`. No sampler is installed or
connected yet, and no device request or reset was sent.

## Private OUT snapshot orchestration

`tt-reader-out-snapshot.h` now orchestrates a bounded 16/24/32-byte copy into
a private 32-byte buffer. Before touching source bytes it requires a successful
sample with matching generation, descriptor address, buffer address and strict
completed-stock-dTD state. After copying it repeats sampling/validation. Failure
clears the private buffer; success leaves bytes beyond the requested length
zero. No backend is invoked and no dynamic allocation occurs. The sampler is
a trusted bounded firmware callback, not a host-provided function pointer.

Four targeted native tests pass. The new test checks all three sizes, private
copy independence after source mutation, nine identity/completion failure
classes on either side of the copy, sampler failures, invalid arguments and
that pre-copy rejection never performs the second observation. Existing
completion, capture and vendor-result tests remain passing.

Hardware sampling is not implemented by this helper: the adapter must prove
descriptor/source ownership, common software exclusion, correctly ordered DMA
and MMIO observations, and capture identity. Equal samples do not exclude ABA
or undetectable writes during the copy. The helper therefore cannot authorize
admission by itself. Source and destination must be valid nonaliasing buffers;
sampler execution must be bounded. ARM linkage, concrete sampling and backend
handoff remain integration work. No device traffic, installation or reset
occurred; published ARM sizes are unchanged.

## OUT descriptor completion predicate

NXP UM10430 Table 429 defines dTD residual bytes in bits 30:16 and status
Active/Halted/Buffer Error/Transaction Error in bits 7/6/5/3. Section
23.10.11.4 requires those status bits clear for success; OUT completion alone
does not imply full length. Stock 10011fb0 computes programmed minus residual
but does not check these error bits. Stock's descriptor builder zeroes its
dTD, sets IOC+ACTIVE and the requested byte count; reader bodies fit one
16/24/32-byte transfer and do not use the ISO multiplier.

`tt-reader-out-completion.h` now checks the strict stock completion shape:
programmed count equals the validated reader size, token is exactly 00008000
(IOC only, residual/status/reserved/MultO clear), and PRIME/FLUSH/endpoint
active/pending SETUP observations are all zero. Both observations around a
future payload copy must satisfy it. Rejection leaves the output count
unchanged. This intentionally rejects a generic IOC-disabled descriptor;
it validates the recovered stock constructor contract, not every legal dTD.

Four targeted tests pass. New native tests cover all bits of each token,
all shorter residual lengths, count mismatches, all nonzero hardware-flag
combinations on either side, unsupported reader lengths and null inputs.
Existing stock byte, capture and callback-result tests remain passing.

The predicate does not read hardware or prove DMA ownership. Identical token
samples do not exclude descriptor reuse between samples (ABA); the adapter
must also bind descriptor/buffer identity to the captured SETUP, enforce
ordering/exclusion and copy into stable private storage before backend use.
Those hooks and the actual received-count handoff remain unwired. ARM layout
is unchanged. No device traffic or installation occurred.

## Vendor callback result and phase adaptation

The stock adapter 10012f70 calls the client only for phases 1 and 2.
Phase 4 handles receive priming itself via 10011f58 and returns 1; forwarding
phase 4 to the reader router is therefore not the client-hook contract.
The client receives context in r0, SETUP words in r1/r2, buffer in r3,
and actual-pointer/phase on stack at the BLX at 10012ff0. The lower installed
bridge hook has a different saved-register arrangement; do not conflate them.

Both the task phase-1 final check at 10012e04 and phase-2 completion path
require result exactly 1 for success. Router result -1 must not be passed
through as a generic true value, nor converted to an unclaimed result that
falls through into another handler. `tt-reader-vendor-result.h` now supplies
separate claimed and stock-result values: router 0 is unclaimed and leaves
outputs untouched; router 1 is claimed success; all other values are claimed
stock failure 0 and zero the returned length when available. The caller must
branch on claimed, then exit the callback even when stock-result is zero.

Four targeted tests pass. New native tests cover success/unclaimed/rejection,
unexpected positive values, integer extremes and no rejection fallthrough;
new stock-byte pins cover the exact phase-1 check, phase-4 direct prime and
client call ABI. This translation is not yet connected to assembly dispatch.
Actual OUT count/buffer stability, phase provenance, prime/cancellation timing,
and hardware/loader gates remain open. No USB traffic or installation occurred.

## Captured state gates the real ARM router offline

`tt_probe_reader_dispatch_guarded` now validates the actual capture at
200023ec and epoch at 200023e8 before calling the six-backend router. It
returns unhandled for unrelated requests before accessing MMIO. For owned
requests it masks ordinary interrupts, reads ENDPTSETUPSTAT, validates the
capture generation and both SETUP words, and holds the guard through backend
admission. Rejection zeros the returned length when supplied and never calls
the router. The native captured-dispatch wrapper and ARM wrapper share the
same capture-match predicate. A common guard prevents software invalidation
between comparison and admission; hardware/DMA can still progress.

Build `/tmp/tt-ahb-state-probe.p3Rart` has near/second/state/AHB-code sizes
3026/852/852/3126. AHB code ends at 20003036, leaving 4042 bytes; near still
has 274 free. AHB SHA-256 is
`8e5cf382cfee2066a09b1088f81648c668a8e205bf88e3030e143c22268c7385`.
The new wrapper adds 132 code bytes and a 32-byte local stack frame, but no
persistent state. Known preparation chain becomes 32+32+72+16=152 bytes;
latest result is 32+32+8+48=120. These exclude upstream callers/exceptions.
Holding the guard through EXECUTE also covers the stock kick chain; its full
interrupt-latency/stack bound remains unproved, so this is not ready to install.

Five targeted tests pass: deterministic combined linkage, validation-before-
call and mask-restoring return path, native stale-capture rejection, all six
base routes, unchanged session-core ABI and generation invalidation. This
connects capture to the real router only inside the offline ELF. The stock
vendor callback still does not call this wrapper: actual phase/received-length
provenance, DMA buffer stability, prime/cancellation behavior, loader and live
validation remain gates. No device traffic or installation occurred.

## Stock setup-copy wrapper linked offline

The observer variant now patches the stock BL at 1001283a to a near-SRAM
tail trampoline at 10017ede, then to `tt_probe_setup_copy` at 20002f18.
The wrapper clears the previous capture and samples epoch under a guard,
restores the entry mask, calls original copier 10011ee4 with unchanged
context/endpoint/destination, then guards capture publication. It returns
the original copier's count unchanged. Stock polling/tripwire behavior is
not moved into the added guard and remains potentially unbounded.

Publication requires endpoint zero, destination=context+128, exactly eight
copied bytes, unchanged valid epoch and two zero ENDPTSETUPSTAT reads around
the software-word snapshot. The only added controller accesses are reads
of 400061ac. The 12-byte capture at 200023ec is explicitly zero initialized
in the loadable state. Hardware setup coalescing, read ordering and the
copy-to-admission linearization still need review: this is not a claim that
PRIMASK stops DMA or new USB packets. The router is not yet consuming this
capture, and no backend is enabled by this hook.

Build `/tmp/tt-ahb-state-probe.thMinB`: near/second/state/AHB-code sizes
3026/852/852/2994, leaving 274 near bytes and 4174 AHB bytes. AHB ends at
20002fb2; code SHA-256
`414a6acb6c334948a452f3cccf0fa3eee0d68853a5017ac718a96bf48a113421`.
Copy wrapper frame is 32 bytes, excluding the stock copier and upstream USB
task. Near trampoline adds no frame; complete call-chain stack remains open.

Five targeted tests pass, covering deterministic combined placement/branches,
saved-mask boundaries around the original copier, exact pointer/length checks,
ordered volatile reads, initialized capture bytes, standalone observer ABI,
unchanged session-core, native capture rejection and pinned original copy-call
bytes. These are static/native checks, not live USB tests. No image packaging,
installation, reset or USB traffic occurred.

## Captured-SETUP dispatch guard (native-tested only)

`tt-reader-captured-dispatch.h` adds a 12-byte capture (generation plus both
SETUP words) and a validating wrapper around the existing command router.
Commit clears any old capture before checking exact eight-byte copy length,
matching nonzero/nonterminal generation and absence of a pending replacement
SETUP. Dispatch rejects owned requests if capture, generation, current SETUP
words or pending status disagree, before invoking the backend. Unowned
requests remain unhandled without modifying the returned-length field.

Four targeted native tests pass. The new test exercises valid OPEN setup/data
phases, every single-bit change of both captured SETUP words, replacement/reset
generation, pending SETUP, invalid copy lengths, null inputs and rejection
without buffer/backend effects. Existing router tests cover all six commands.
This wrapper is not yet linked into the ARM adapter or installed.

The caller must prove the capture observations: normal ENDPTSETUPSTAT may be
nonzero before stock acquires the initial SETUP; the required zero observations
refer to absence of a **replacement** after acknowledging/acquiring that packet,
not a requirement that initial SETUP never be pending. Hook placement must tie
the generation and software snapshot to the same acquired packet and exclude
the stock task reusing/changing its context. A mere call with current generation
after an unobserved replacement does not satisfy this contract. Hardware can
change while interrupts are masked, so MMIO/tripwire proof remains necessary.
The common exclusion must extend through validation and backend admission.

No new MMIO, firmware packaging or device traffic occurred. Current ARM sizes
remain unchanged; actual stock-copy capture and completion/prime integration
remain Phase 6 work, not established by these native tests.

## Reset invalidation now has a compound interrupt guard

The observer-enabled reset wrapper now saves entry PRIMASK and masks ordinary
interrupts across both generation advance and session/policy revocation.
Each nested helper restores the already-masked value; the outer wrapper
restores the original mask after DMB, before returning to stock reset. This
removes the intermediate-state window for future capture code using the same
ordinary-interrupt exclusion contract. NMI/fault handlers must not access
these objects; DMA and hardware SETUP arrivals are not stopped by PRIMASK.

The wrapper is 38 bytes (plus two alignment bytes before the following
function), up from 20. It saves 32 stack bytes; with the 16-byte revoker the
known nested cost is 48, up from 40. Full ISR/exception stack and time bounds
remain open. Build `/tmp/tt-ahb-state-probe.kEROV5` has near/second/state/AHB
sizes 3010/852/840/2840, leaving 290 near bytes and 4328 AHB bytes. AHB code
SHA-256: `f3fc19ff984a48dab5c36677f5b3a20ea02194941ca537488503fbd61e44dfbf`.

Four targeted tests pass: combined deterministic hook bytes and nested mask
restoration, unchanged session-core ABI, setup epochs and session/enumeration
transitions. This is static evidence, not interrupt-injection or live proof.
Guarded setup-data capture and completion admission remain unwired. No USB
request or installation occurred.

## Bus reset now invalidates captured generations offline

In `--with-setup-observer` only, the existing USB reset wrapper calls the
guarded generation observer before the reader session/policy revoker. Both
calls share the wrapper's saved stock arguments/LR. Advancing, rather than
zeroing or terminally closing the tracker, invalidates earlier transfers while
allowing enumeration to proceed to a new SETUP identity. Saturation remains
terminal. This does not reopen a CLOSED reader session or clear its journal.

The wrapper grows from 16 to 20 code bytes. Its 24-byte register save is
unchanged; the observer uses no additional stack, and the subsequent revoker
still uses 16 bytes (40 known nested bytes before stock reset). Generation
advance and session revocation have separate guards, not one atomic compound
transaction; no capture/submission path is connected on the strength of this
ordering alone. Full interrupt/scheduling exclusion remains to be verified.

Build `/tmp/tt-ahb-state-probe.ocP8ko` sizes near/second/state/AHB-code are
2990/852/840/2840. Near has 310 bytes free; AHB remains 4328 free. The shared
observer veneer moves to 10017e8c, SETUP trampoline to 10017eaa; helper/state
stay 20002ef8/200023e8. AHB code SHA-256 is
`4673cb36646f2bd5310f68e6c382f577750ea7f817047391b57b0d0fedd0d250`.
Cross-bank call operands change, so same-size sections need not retain hashes.

Five targeted tests pass: combined deterministic branches/layout, epoch reset
and mailbox loss, unchanged session-core ABI, pristine-enumeration/session
closure, and standalone SETUP ABI. No constructor reset interception, guarded
setup capture, completion validation or hardware execution is claimed. No USB
traffic or firmware installation occurred.

## Observer jointly linked with explicit state bytes

New `--with-setup-observer` combines the session-core, cancellation adapters
and SETUP observer in one linked image. The observer trampoline is now
10017e9c, helper 20002ef8, private epoch 200023e8. `.setup_epoch` is explicitly
initialized and included after the session in `.ahb_state` (PROGBITS), whose
dump is TTB3 followed by 836 zero bytes. This removes the standalone NOLOAD
artifact assumption; it does not prove the TT loader copies those bytes.

Build `/tmp/tt-ahb-state-probe.do3IPA` sizes near/second/state/AHB-code are
2986/852/840/2840. Near has 314 bytes free; AHB code ends at 20002f18 with
4328 bytes free. AHB code SHA-256 is
`a5cb96f147f489268e6c8966253cc66be55fb55e4fb3c40aaee38eac9d86db73`;
state SHA-256 is
`e19c2aae932f79fe9382bf14889af28e027c5705bf233e7e7975599bf75ec1de`.
The new combined test verifies deterministic repeated sections, initialized
state type/bytes/address, no overlaps/undefined globals/relocations, hook
branches and save/restore bytes, veneer/helper/state targets and zero helper
stack frame. Six targeted tests pass including older placement variants.

Reset invalidation, guarded capture of generation with setup bytes, checking
at completion/prime, and cancellation action execution remain unwired. The
observer only tracks interrupt SETUP observations; it does not make the reader
router operational. Loader delivery, hardware SRAM ownership/execution and
full stack/timing validation remain installation gates. Nothing was packaged,
installed, flashed or sent to USB in this step.

## SETUP observer trampoline: standalone ARM probe

`reader_setup_hook.S` replaces the four-byte STR.W at 1001209c with a
B.W to 10017ea0. Using B rather than BL preserves the original LR. The hook
saves r0-r3/r12/LR (24 bytes), then APSR plus padding (8 bytes), invokes the
observer through a long-call veneer, restores flags/registers, replays the
exact original `str.w r1,[r0,#1bc]`, and branches to 100120a0. It executes
before stock's callback-null test and before mailbox admission. The callback
and the hardware acknowledgement remain stock operations.

The guarded observer at 20002f00 advances a private four-byte epoch at
20003ffc, saturating at ffffffff; it restores original PRIMASK after DMB and
has a zero-byte compiler frame. The hook adds 32 bytes of transient stack,
preserving entry stack alignment, but full ISR/exception stack coverage is
still required. Hook+veneer costs 42 bytes; helper costs 32. These standalone
probe addresses avoid the current combined build's occupied ranges, but the
objects have not been jointly linked or packaged with that build.

`test_reader_setup_hook.py` verifies two deterministic builds, original-image
SHA and displaced bytes, B/BL destinations, exact save/restore/flag instructions,
veneer target, saturation instructions, PRIMASK sequence, stack report and
absence of undefined symbols. Five targeted tests pass. This is static ABI
evidence, not CPU emulation or live USB execution.

The standalone `.setup_state` is NOLOAD: it explicitly does **not** establish
boot initialization. Integration must allocate/initialize state, close it on
validated reset/disconnect paths, expose guarded captures, and verify the
setup-copy/prime contract (including coalesced events). SRAM ownership and
execution permissions remain open. No firmware installation or device traffic
was performed for this probe.

## Non-reusing SETUP identity core

`tt-reader-setup-epoch.h` adds a four-byte, monotonically increasing transfer
identity. Zero is unbound; ffffffff is terminal exhaustion/closure and never
a valid capture. Observing SETUP invalidates the previous capture, even when
the stock single-event mailbox refuses delivery. Reset/disconnect closes the
tracker terminally; no per-request reset or wrap/reuse is supported.

The native integration test combines this tracker with timed cancellation
and a model of the recovered mailbox admission rule. It verifies replacement
SETUP invalidates cancellation whether delivery succeeds or is rejected,
and checks final-ID exhaustion and close. Four targeted tests pass. This is
not a live interrupt ordering test or a complete USB simulation.

The required hook belongs before the mailbox callback, not inside the task's
phase-1 handler. The raw SETUP branch at 1001209c is before the callback-null
test at 100120ae and call at 100120b6; it is a candidate observation boundary,
not an approved patch. Multiple SETUPs coalesced by hardware may share one
interrupt observation. A capture must therefore also validate pending SETUP
status and the stable setup-copy/prime contract under appropriate exclusion.
Generation comparison alone cannot prove those hardware conditions.

No tracker instance, interrupt patch or MMIO access has been added to the ARM
layout. The previously measured sizes remain current. Implementing and
verifying that hook, capturing identity with setup data, and connecting checks
to completion/cancellation are the next integration work.

## Cancellation ARM linkage and bounded control flow

The session-core build now links `reader_cancel_arm_probe.c` into AHB code.
Its begin and step adapters compile to 30 and 104 bytes, plus two bytes of
alignment, adding 136 bytes total. Each uses a 16-byte compiler-reported
stack frame and makes no calls. The caller supplies an aligned, serialized
20-byte timed cancellation state; no persistent instance is allocated yet.
The existing router and USB hook do not invoke these adapters.

Build `/tmp/tt-ahb-state-probe.jYsF8E` has AHB code SHA-256
`cf3d75c5ccda75ca5360dfd81a7f0f4761c3412a4ec3e5e12b5f3f90067fb3d8`.
Near/second/state/AHB-code sizes are 2944/852/836/2806; AHB code ends at
20002ef6, leaving 4362 bytes. This supersedes earlier fit figures, without
changing old non-session build variants.

The ARM regression reconstructs both adapters' branch graphs and verifies
every instruction is reachable with no cycles; backward branches to shared
returns are handled explicitly. It checks no calls/literal words, no global
undefined symbols in the linked image, deterministic repeated section bytes,
and the exact stack frames. This proves finite compiled decision control flow,
not elapsed execution time, coherent MMIO sampling or hardware quiescence.
Six targeted native/ARM/static regressions pass. SRAM execute/ownership,
loader delivery, generation provenance, MMIO adapter and scheduling remain
unproved; no firmware was packaged or installed.

## Cancellation expiration in raw ticks

The integration-facing `tt_cancel_begin_timed` / `tt_cancel_step_timed`
wrapper now adds a start tick and timeout to the observation-count decision
core. A timeout must be in 1..7fffffff. Unsigned elapsed subtraction supports
32-bit wrap; expiration wins at the exact deadline, including when hardware
is idle or an earlier sample reported READY. Failure remains sticky. This
adds eight bytes of state to the untimed decision structure but is not yet
linked into the experimental ARM build; its published sizes are unchanged.

Native tests cover five start ticks, four valid timeout boundaries, all eight
hardware flag combinations at expiration, invalid timeout values, wrap after
failure and a stalled tick source exhausting the observation budget. The
cancellation, router and stock evidence tests pass (three tests total).

This is not a measured real-time guarantee: calls must occur at least once
per half clock range while pending, and the adapter must prove clock progress,
units and its maximum scheduling delay. No milliseconds are inferred from
the stock tick. No helper initiates reset, releases DMA memory on failure,
or primes a new transfer. Hardware hooks and cancellation failure reporting
remain unfinished Phase 6 integration work.

## Bounded cancellation decision core (not installed or linked)

`tt-reader-cancel.h` turns the recovered flush sequence into one bounded
decision per observation. It waits while PRIME or FLUSH is pending, requests
FLUSH if STATUS remains active, and reports READY only for all-clear flags.
An exhausted observation budget, invalid flag, or changed transfer generation
fails terminally. Renewed hardware activity after READY also invalidates it.
FAILED never authorizes descriptor reuse. This core performs no MMIO, waits,
allocation, or stock calls; it is not yet part of the ARM payload.

The caller must provide serialized EP0 observations/actions, a generation
that cannot wrap/recur during the attempt, ownership of affected descriptors,
and a deadline for time between observations. A returned READY is a snapshot,
not an enduring hardware guarantee: recheck replacement SETUP and ownership
before linking/priming anything. An observation bound alone is not a wall-clock
bound. Interrupt hook placement, host-visible failure and scheduling remain
integration work; no timeout recovery or automatic device reset is claimed.

The native UBSan test covers all eight hardware-flag combinations, a complete
prime/flush/idle sequence, permanent busy states, zero budget, invalid flags,
generation replacement and terminal failure. Three targeted cancellation,
stock-byte and router tests pass.

`reader-ep0-flush-toggle-callers.txt` records the recovered direct callers of
10011e68: 1000bd84, 10012ba2 and 10012d5c. The USB task callers are in endpoint
configuration/interface handling, not its SETUP-copy entry. This is limited
direct-reference evidence, not proof that no other indirect flush exists.

## Actual endpoint flush versus disable/clear-stall

The low-level export `reader-usb-lowlevel-raw.txt` identifies the actual
per-endpoint flush at 10011e34, not 10011de8 (endpoint disable) or
10011eb8 (clear stall/reset data toggle). At 10011e4a it writes the selected
endpoint bit to controller+1b4, polls that bit until clear at 10011e50,
then tests controller+1b8 and repeats the flush if still active. Neither
loop has a software timeout. NXP UM10430 23.6.20/Table 418 distinguishes
this operation from endpoint completion acknowledgement: an in-progress
packet can finish before flush completes.

The recovered direct caller is 10011e68, which flushes then resets the
endpoint data toggle. This limited reference result does not exclude indirect
calls or prove that replacement SETUP always reaches a flush. The descriptor
builder 10011a74 independently waits for endpoint status to clear before
zeroing/reusing its 32-byte dTD; that wait also has no software timeout.
Do not call the stock flush blindly inside a bounded reader critical section.
The shim still needs an evidence-backed cancellation/prime protocol, including
failure handling without reusing a DMA-active descriptor.

Exports `reader-ep0-flush-functions.txt`, `reader-ep0-flush-callers.txt`,
and `reader-ep0-actual-flush-callers.txt` retain the distinction and call
evidence. The exact flush loop and descriptor wait instructions are now
pinned by the stock EP0 test. No device commands or patches were applied.

## EP0 task delivery is a single occupied event slot

Registration at 10013032..1001304a passes callback 100126c5 (Thumb) to
1001311c for endpoints 0 and 0x80. The registration helper maps endpoints
to callback/context slots in the context+150 table. The callback body at
100126c4 checks busy word 10004b68; when nonzero it returns 0 immediately,
without storing the new event. Otherwise it stores r1 at 10004b58, marks
busy=1 and calls 1008446e with object 10004b60. The USB task clears busy
at 10012f68 only after processing the selected event, before looping to its
wait call. This is not a FIFO and does not preserve a second event while busy.

The interrupt sites previously recovered do not inspect the callback return
before continuing/acknowledging completion. Consequently a reader shim must
not assume that every SETUP interrupt produces a task phase-1 notification.
This is a static delivery limitation, not evidence of a reproduced live fault
or proof that hardware retry cannot recover it. The next integration work
must account for replacement SETUP at the hardware/interrupt boundary and
the descriptor lifecycle, rather than relying solely on a task-level cookie
or phase sequence. No change to stock scheduling is made by this audit.

Artifacts: `reader-ep0-callback-region-raw.txt`, `reader-ep0-task-tail-raw.txt`,
`reader-ep0-event-registration.txt`, `reader-ep0-register-raw.txt` and
`reader-ep0-register-helper.txt`. Callback, registration arguments/pointer
and task clear instructions are pinned against stock by the EP0 evidence test.

## SETUP priority and stale OUT completion audit

New stock exports `reader-ep0-interrupt-events.txt`,
`reader-ep0-interrupt-raw.txt` and `reader-ep0-setup-entry-raw.txt` establish:

- At 10012090 r1 becomes 1. A nonzero ENDPTSETUPSTAT at controller+1ac
  causes a write of 1 to ENDPTCOMPLETE (+1bc), clearing the pending EP0 OUT
  completion bit, before callback event 1 at 100120b6.
- Only afterward does 100120ba sample ENDPTCOMPLETE for completion dispatch;
  the OUT callback receives event 2 at 100120e2. Thus an already-pending OUT
  completion is explicitly discarded when SETUP is observed in that branch.
- The USB task SETUP case calls 10011ee4 with context+128 at 1001283a,
  copies wLength into the IN count, then invokes phase 1 at 1001284a.

Raw instruction sequences are pinned against the original image SHA by
`test_reader_ep0_length_evidence.py`. The NXP UM10430 local reference,
23.6.22/Table 420, specifies write-one-to-clear completion semantics.
Sections 23.10.8.1.2 and 23.10.8.2 separately require flushing/deallocating
pending prior control descriptors and checking for a replacement SETUP after
priming. The observed completion-flag clear is **not** descriptor flushing.

This closes one stale-event question, not the complete abort gate. Still trace
the registered callback's event delivery/serialization and the descriptor
flush/prime replacement path, including SETUP arriving after the interrupt's
status read. Do not infer a valid received length solely from current setup
wLength or install the shim based only on this priority evidence.

## Command router linked to guarded ARM backends (offline)

`tests/reader_dispatch_arm_probe.c` now binds all six candidate routes to
the real OPEN, STATUS, PREPARE, RECEIPT, submit/kick and latest-result
backends in `--with-session-core`. The compiler resolves the constant table
to six direct calls, including a linker-generated AHB-to-near kick veneer.
The latest-result adapter holds the PRIMASK guard while reading the private
journal request ID and calling the independently guarded result encoder;
the inner guard restores the already-masked value before the outer restores
the original value. No new mutable state or allocation is introduced.

Build `/tmp/tt-ahb-state-probe.EuPSVQ` measures near/second/state/AHB-code
as 2944/852/836/2670 bytes. AHB code ends at 20002e6e, leaving 4498 bytes;
SHA-256 `4754f90950e15e9f648311428c59146e71a3add6a9dd2f18c8a1a72bce25e5ea`.
Router and latest-result local stack frames are 32 and 8 bytes. Known nested
preparation cost is now 32+72+16=120 bytes; latest result is 32+8+48=88.
These exclude upstream USB callers, exceptions and the full stock kick chain,
and are not a complete worst-case stack bound.

This is **not** the stock EP0 ABI. Its received-length, capacity and phase
arguments must come from a verified shim, not from blindly trusting wLength.
Setup replacement/abort continuity, initialization, SRAM ownership/execution,
loader delivery and full stack bounds remain live-installation gates. No
stock USB handler was connected, policy enabled, firmware packaged or device
touched in this step.

## Initial enumeration must not consume OPEN

Integration exposed a lifecycle defect: the new USB reset hook would close
an untouched UNBOUND session during normal host enumeration, making the first
OPEN impossible without a firmware restart (and the next enumeration would
repeat the problem). The shared invalidation helper now leaves state unchanged
only when session=UNBOUND, reader=IDLE, high-water ID=0, request ID=0 and
published policy count=0. Under the initialized session state machine this
means no OPEN or reader operation has occurred. This is not a reconnect or
corruption-recovery mechanism: no field is reset and CLOSED never reopens.

Tests simulate repeated pre-OPEN invalidations, successful first OPEN, then
terminal reset after OPEN even before preparation. Independently changing
each of the five pristine predicates forces closure/revocation. Existing
used-session journal/ID preservation tests remain. The whole check and state
transition are under the same ARM guard; stores may reorder internally, but
no ordinary interrupt can observe the intermediate state.

AHB code grows by 16 to 2286 bytes (ends 20002cee, 4882 free). Revoker's
frame grows from 8 to 16, so the USB reset wrapper/revoker chain now adds
40 bytes, not the historical 32. Other code/state sizes remain unchanged.
Build `/tmp/tt-ahb-state-probe.3zjJ0q`; AHB code SHA-256
`845cb643b46081e1e548e98a066b3be070df9901a584a031b7744bd405b7d64f`.
Boot initialization, hardware reset timing and live gates remain unproved.

## USB0 bus-reset revocation hook linked offline

The session-core build now replaces the four-byte BL at 100125b6 with a BL
to a 16-byte near-SRAM wrapper at 10017d1c. It saves r0-r3/r12/LR (24 bytes),
calls the guarded session/policy revoker through a long-call veneer, restores
those registers and tail-branches to the original reset routine 10011914.
The original continuation 100125ba remains in LR; the registered stock reset
callback after that address is untouched. This path is the USB0 interrupt
handler's bus-reset branch, whose fixed controller base is 40006000.

Only that interrupt call is intercepted, not the constructor's reset call.
Startup ordering/state initialization still require proof before installation;
this hook is not claimed to cover suspend, unplug without reset, every abort,
or every setup replacement. Session closure remains terminal and does not
reset the journal/ID high-water mark or silently reopen a reader connection.

Known extra stack is 24 wrapper + 8 revoker = 32 bytes before the stock reset
begins; the wrapper restores its frame before tail entry into stock. Actual
interrupt nesting and available stack remain unmeasured. Near code is 2944
bytes (356 free); second/AHB state/AHB code remain 852/836/2270 bytes.

Five targeted tests pass: original call-site byte pins, BL/return semantics,
saved-register mask, revoker veneer and stock tail destination, repeated-build
identity, older layouts and session close behavior. Raw call-site evidence is
`reader-usb-reset-callsite-raw.txt`; example build
`/tmp/tt-ahb-state-probe.j2TBbS`. Nothing was packaged or installed.

## EP0 programmed count initialization recovered

Raw descriptor builder 10011a74 preserves requested length in r11, clamps it
to 4000 hex, writes that value into dTD token bits 30:16 and returns it in r0.
OUT wrapper 10011f58 stores that return at `context+(endpoint+4c)*4`, exactly
the programmed-count location subsequently used by 10011fb0. Reader OUT
sizes 16/24/32 are below the clamp. Vendor receive setup initializes buffer
pointer to context+2a and remaining count from wLength before scheduling.

Thus, assuming a valid residual in 0..programmed and an unchanged transaction,
the completion-counter arithmetic now has an identified initializer, not an
assumed starting value. Pinned tests cover descriptor length insertion, saved
count store, vendor initialization and every residual for all three sizes.
This does not prove hardware residual validity or transaction continuity.

Setup acquisition 10011ee4 uses the controller tripwire while copying the two
setup words. Descriptor builder 10011a74 also polls endpoint status, and OUT
wrapper 10011f58 polls prime status on its non-type-1 path. These are stock
poll loops without a software timeout; they must not be described as a
wall-clock-bounded API merely because the reader router itself is bounded.

The reset trace identifies a concrete additional lifetime path: interrupt
handler 10012028 calls controller reset 10011914 at 100125b6, then a registered
reset callback. The new reader has no hook on that reset path yet. Setup
replacement/abort ordering and reset-triggered session revocation remain
necessary before EP0 integration. Fresh evidence is
`reader-ep0-transfer-init[-raw].txt`, `reader-ep0-descriptor-init-raw.txt` and
`reader-ep0-reset-callers.txt`. No USB traffic or device changes occurred.

## Stock OUT completion provenance traced

The vendor callback does **not** expose an independent received count through
its length pointer. At 10012faa..10012fb2, adapter 10012f70 copies setup
wLength (`context+12e`) back into `context+11c`, then passes that address to
the vendor handler. Reading `*actual` in our existing hook would therefore
only recover the requested length, not prove receipt.

Upstream, event-2 processing at 10012e88 calls 10011fb0, advances the buffer
pointer by its result, subtracts it from the 16-bit remaining count at +11c,
and invokes phase-2 callbacks only when that remaining count becomes zero
(10012e96..10012eaa). The count helper subtracts dTD token residual bits
30:16 from the saved programmed count. Under intact initialization and bounded
descriptor residuals, a short transfer cannot reach our data callback merely
because wLength matches. Phase-2 provenance, rather than the reset length
pointer, is the useful next integration lead.

The vendor fall-through path accepts exactly return value 1; other results
reach the EP0 IN stall call at 10012edc. Callback-chain behavior must also be
respected: do not treat a nonzero router rejection as successful handling.

Fresh evidence exports are `reader-ep0-dispatch-callers.txt`,
`reader-ep0-vendor-adapter-raw.txt`, `reader-ep0-out-counter-raw.txt`,
`reader-ep0-completion-raw.txt` and `reader-ep0-received-count[-raw].txt`.
The new pinned test checks key stock instructions and conditional short/split
transfer arithmetic. It does not prove count initialization, setup replacement,
abort/reset ordering, all callback entry paths or hardware descriptor validity.
Those remain before feeding a proven completion length into the router.
No live short packets or other USB operations were sent.

## Bounded USB router implemented offline

`tt-reader-dispatch.h` defines candidate request-69 subcommands 30..35 for
OPEN, STATUS, PREPARE, RECEIPT, EXECUTE and latest RESULT. These values are
not installed or wired into the existing bridge. The router checks exact
vendor/device direction, zero index, command-specific wLength, callback phase,
data capacity and an independently supplied actual received-byte count.
OUT setup acceptance performs no operation; only the full data completion
invokes an OUT backend. IN operations require setup phase and zero received
OUT bytes. Every response is at most 36 bytes.

Owned malformed requests return rejection rather than falling through to the
stock/monitor protocols. Unrelated requests return unhandled without changing
the actual-length field. Backend callbacks are trusted firmware pointers, not
host-provided addresses. EXECUTE accepts only BUSY=0 or PUBLISHED=16 from its
backend; other outcomes reject. Acceptance is not DSP completion, and an
uncertain execute status must be resolved by result polling, not blind resend.

Actual-C UBSan tests cover all six routes, setup-without-execution, wrong
direction/recipient/type bits, every bit of wIndex/wLength, short capacity,
short/long received counts, invalid phases/null pointers/missing callbacks,
backend rejection, BUSY handling and unrelated-command preservation.

This is a router-core test, not an EP0 integration test. Before binding it,
recover and verify the stock callback's phase/data-length contract, ensure
rejection maps to a bounded USB failure, connect latest-result lookup under
the same guard, and include the router in the combined ARM/stack budget.
Never replace actual received length with setup.wLength: a short OUT payload
must not cause stale buffer bytes to be interpreted as a full command.
No device was accessed, no policy enabled and no firmware packaged.

## Guarded ARM receipt and result reads linked

The session-core variant now has `tt_probe_session_receipt(out36)` and
`tt_probe_session_result(id,out36)`. They read the private session and journal/
lifecycle and encode the complete cookie-prefixed response under a single
saved-PRIMASK interval. Result reads reject null output and non-BOUND sessions
before snapshot polling; matching-ID snapshots retain existing deadline and
payload-sanitization rules. These are trusted internal adapters, not USB
request handlers; the dispatcher must supply valid disjoint output storage
and enforce its eventual request/session policy.

The receipt adapter has a 40-byte static frame and no calls. The result
adapter has a 48-byte frame and calls only the zero-stack lifecycle poll.
Tests inspect guard/session-check ordering, actual RDA1/RDR1 constants,
call targets and stack reports, alongside existing cross-language codecs.
Five targeted tests pass, including older layout regressions.

AHB code is now **2270 bytes** at 20002400..20002cde, leaving **4898 bytes**;
near/second/state remain 2928/852/836. Artifact:
`/tmp/tt-ahb-state-probe.VRR6hf`; AHB code SHA-256
`acbde5a00ece4771f61ea845b237bc1aa015de6ae05237416e875a0048490a8d`.
No USB binding, firmware packaging, installation or live gate changed.

## ARM execution path now requires the envelope

In `--with-session-core`, `tt_probe_submit_and_kick` now accepts and forwards
the 24-byte execute envelope to `tt_probe_policy_submit`; there is no no-argument
submit entry in this variant. The latter holds one saved-PRIMASK interval over
session/magic/ID validation and actual publication. It still samples the fixed
clock/binding/readiness first, but rejects malformed/stale requests before
deadline polling, owner/ring access or lifecycle mutation. Ordinary variants
retain their earlier ABI and reproducible layout.

The linked kick wrapper forwards original r0/r1 unchanged through the long-call
veneer. It proceeds to scheduling only for PUBLISHED=16, after submit restores
the mask. Existing second-check behavior remains: if readiness disappears
after publication, revocation records disconnection but the wrapper still
reports publication, not a retryable failure. A USB handler is still absent.

Compilation now shares a 16-byte-stack cookie matcher between prepare/submit.
Their own frames remain 72/40 bytes: known nested costs are therefore 88 bytes
for preparation and 16+40+16=72 bytes for the kick-to-submit-to-cookie chain,
before external callers/exceptions. The separate stock kick chain still needs
its complete budget. Byte decoding uses four LDRB instructions and zero stack.

AHB code is **1866 bytes** at 20002400..20002b4a, leaving **5302 bytes**.
Near/second/state remain 2928/852/836. Evidence build:
`/tmp/tt-ahb-state-probe.rYlU2G`; AHB SHA-256
`4fc790dbae66a81c86d8f19167ad7f5e515d0f236b5645e29298f0b1f6276645`.
Five targeted ARM/layout/core tests pass. This proves offline wiring, not
physical publication, timing, execute permission, ownership or loader delivery.

## Execute envelope joined to submission core

Rust `HostSession::execute_body` now produces the 24-byte envelope
`cookie:16 | RDX1 | request_id:u32`. It requires an active session and a
diagnostic-partition ID. The caller must obtain that ID from a validated
preparation receipt; the encoder itself does not track receipt provenance.

`tt_session_read_submit` checks exact length, cookie, magic and full current
ID before polling lifecycle deadlines or accessing frame/ring pointers. It
then invokes the existing submission core under the caller's common exclusion.
Malformed or stale requests cannot expire somebody else's prepared request
or publish a newer frame. BUSY preserves the original prepared transaction;
successful publication transitions to INFLIGHT, preventing another publish
for a repeated execute request. Completion still requires a result query.

The Rust-to-C UBSan fixture passes a real Rust envelope into the actual C
submission core with a synthetic ring. It mutates each of the 24 bytes and
all lengths 0..25 except 24, using null backend pointers and an expired time
to verify rejection before backend access or state mutation. It also covers
BUSY then publish, repeated execute, old-ID execute after preparing a new ID,
and closed-session rejection. Four targeted cross-language/core tests pass.

This does not yet replace the ARM variant's trusted internal submit entry or
bind a USB EXECUTE handler. Guarded ARM wiring and its updated code/stack costs
remain next. No remote command assignment, actual DSP packet or device write
was introduced by this work.

## Guarded session core linked in experimental ARM variant

`--with-session-core` extends the experimental AHB-code layout with a private
20-byte session at 200023d4. OPEN, status, full-envelope preparation and
revocation each save PRIMASK, disable ordinary interrupts, perform their
operation, issue DMB and restore the saved mask. Preparation validates its
session and performs journal handling within that one interval. Existing
close/model hooks call the same revoker, which now closes the session before
revoking policy. Internal submission refuses UNBOUND/CLOSED sessions.

The variant uses `-mno-unaligned-access` for policy/wire objects: default ARM
compilation had combined byte reads into unaligned word loads. This avoids
requiring an unproved CCR.UNALIGN_TRP setting for byte-aligned USB input.
Preparation's 72-byte frame includes its byte-decoder call sites; OPEN/status/
revoke/submit frames are 16/28/8/40 bytes, excluding callers/exceptions.

Combined sizes are near 2928, second-bank 852, AHB state 836 and AHB code
1806 bytes. AHB code starts at 20002400 and ends at 20002b0e, leaving 5362
bytes to the physical bank ceiling. Earlier variants retain their layouts.
This is still an offline ELF: no USB dispatcher, remote EXECUTE cookie gate,
USB-reset hook, approved policy population or loader packaging is present.
Guard instructions do not establish privileged execution, NMI/HardFault
exclusion, masked-time bounds, runtime ownership or MPU permissions.

Evidence build `/tmp/tt-ahb-state-probe.CExSgh`; AHB code SHA-256
`b8b6f4a42f4f4d99844b02c3eeaf4a1be59f2f770dc63bbb5fe952bbc8daa36c`.
The new regression checks repeatability, zero-initialized state, placement,
guard ordering, byte decoding, revocation ordering and static stack reports.

## Session validation joined to preparation core

`tt-reader-session-transaction.h` now joins envelope validation directly to
the existing host journal/preparation operation. Session matching occurs
before journal lookup, including the replay path. Thus closing a session
also rejects a formerly valid preparation receipt replay; it cannot bypass
closure just because its token already exists. The helper does not acquire
exclusion itself: the future ARM dispatcher must hold the common saved-PRIMASK
interval over the whole call, not lock the two operations independently.

The trusted lifecycle close helper closes the session and revokes policy
together, retaining journal, prepared-frame bytes and burned ID high-water
mark. It is not a remote CLOSE handler and supplies no unauthenticated path
for a USB request to close another session. Remote command gating is still
unimplemented.

An actual-C UBSan fixture checks unbound/mismatched/malformed requests leave
the entire owner fixture unchanged, first preparation and identical replay,
conflicting replay rejection, closure revocation with preserved journal/ID,
rejection of old/new tokens after closure, denied reopen and repeated close.
Five targeted integration tests pass. This is sequential core testing, not
interrupt/concurrency proof. No ARM linkage budget, USB command assignment,
installed firmware or live gate changed; guarded dispatcher wiring remains.

## Real session status and ARM wire costs

The C `tt_session_status_encode` now emits the 24-byte RDS1 observation,
including UNBOUND/BOUND/CLOSED. Invalid phases/null pointers reject without
changing output. Like the other encoders it requires a coherent serialized
snapshot and disjoint output. The C-to-Rust fixture uses this real status
instead of a synthesized reply, exercises all three phases, and mutates every
status byte to verify rejection. No physical session is established by this.

`tests/reader_wire_arm_probe.c` exposes all four actual wire adapters for
standalone Cortex-M3 Thumb `-Oz` compilation. Current `.text` is **492 bytes**:
status 100, preparation 92, result 160, receipt 140. Static stack frames are
respectively **28, 16, 40, 40 bytes**, excluding callers/exceptions. The object
has no undefined symbols. This is not yet combined linkage, transport dispatch,
session OPEN/CLOSE code or the 20-byte persistent session state.

The current combined layout has only 394+12=406 executable bytes remaining;
these standalone adapters already exceed that aggregate by **86 bytes**,
before further dispatcher code/alignment/possible branch veneers. Actual final
linkage may change costs; this measurement establishes that simply appending
these four standalone functions cannot fit the current local-code budget.
AHB capacity is not proof of execute permission or runtime ownership.

`tests/test_reader_wire_arm.py` rebuilds twice, compares code bytes, pins text
size and static stack reports, and checks for unresolved helpers. The probe
does not change installed firmware or existing memory placement.

## Session-scoped responses cross-tested

`tt_session_result_encode` and `tt_session_receipt_encode` now produce the
36-byte cookie-prefixed RDR1/RDA1 responses consumed by Rust `HostSession`.
Both require a BOUND session and nonnull inputs/output. Inner validation
precedes cookie publication, so every rejected encode leaves all 36 output
bytes unchanged. Caller must supply disjoint buffers and hold exclusion
across the coherent session and result/journal snapshot; these functions
do not acquire locks or implement USB dispatch.

The actual C producer now emits eight session-wrapped result records and
one receipt into the Rust consumer. Successful envelope checks are followed
by the appropriate body decoder, including exact preparation parameter echo.
For each C-produced record Rust rejects every individual cookie-byte mutation
and all lengths 0..37 except 36. A mismatched cookie terminally closes the
host object, which then rejects even the original valid record. C tests use
unaligned output and verify null, unbound, closed, corrupt-phase and invalid
body rejection without output mutation. Four targeted Python integration
tests pass; Rust codec tests also pass.

These functions remain outside the ARM fit probe and installed firmware.
Actual RDS1 status encoding, fresh cookies, startup/reset lifecycle wiring,
serialized USB dispatch, combined memory/stack fit and live behavior remain
unproved. Fixed cookies/synthetic session observations here are fixtures only.

## Session-scoped preparation cross-tested

`tt-reader-session-wire.h` now validates the complete 32-byte preparation
envelope: exact length and nonnull arguments, BOUND session plus all sixteen
cookie bytes, then the existing RDP1 body decoder. Rejection leaves decoded
output and session unchanged. The future dispatcher must hold the same
exclusion across this check and transaction preparation; a successful decode
alone does not authorize a later, unprotected transaction.

The cross-language fixture now establishes a Rust HostSession and streams
128 full envelopes into the actual C decoder through an unaligned buffer.
Tests cover every cookie-byte mismatch, unbound/closed/corrupt phases, null
arguments, all lengths 0..33 except 32, malformed magic and invalid fields.
Four targeted Python tests pass (session, preparation, result, host journal).
The fixture's fixed cookie and synthetic RDS1 observation are test inputs,
not fresh-cookie generation or proof of device session establishment.

No USB dispatcher, ARM linkage, device write or live validation was added.
This closes the preparation-envelope codec gap only; response envelopes,
session initialization/reset hooks, serialized dispatcher integration and
their combined memory/stack budgets remain outstanding.

## Rust session state enforces one OPEN attempt

`HostSession` now transitions Fresh -> Opening before returning the cookie
for its sole OPEN attempt. Repeated `take_open()` calls fail, including after
success or an uncertain transport completion. A read-only 24-byte observation
`RDS1 | phase:u32 | cookie:16` activates only when phase is BOUND=1 and the
entire cookie matches. Invalid, unbound, closed or mismatched observations
terminally close that host object. A matching later observation cannot revive
it, and reported transport loss closes it too.

Active preparation produces a 32-byte cookie-prefixed RDP1 body. Receipt and
result envelopes are exactly 36 bytes (cookie plus twenty-byte RDA1/RDR1),
with cookie/length checked before the existing full-token or full-ID decoder.
The host must still call the appropriate body decoder; envelope acceptance
alone is not a validated receipt/result. This is not authentication.

Rust tests exercise lost-ack resolution without another OPEN, reset observation,
every mismatching cookie byte, closure and transport loss. Existing C session
and cross-language body tests remain applicable. Device-side session-envelope
encoding/dispatch and USB transport integration are still absent. The constructor
takes a supplied cookie; generating fresh random cookies and preserving physical
device identity are obligations of the future transport layer, not implemented
by this type. No installed firmware, memory budget or live gate changed.

## One-time session gate implemented offline

`tt-reader-session.h` adds a 20-byte state: phase plus a 128-bit host cookie.
An initially UNBOUND instance accepts one nonzero cookie, becoming BOUND.
All later OPENs, including identical repeats, fail without mutation. Only
BOUND plus an exact sixteen-byte match permits a state-changing operation.
CLOSED/corrupt phases deny all operations and cannot be reopened. Closing
must occur in the same serialized interval as policy revocation; it never
resets diagnostic IDs or the transaction journal.

This addresses accidental stale requests, not authentication or hostile USB
clients. Fresh host-cookie generation, protected startup initialization and
connection/reset callback integration are not implemented or proved by this
header. It is not yet linked into the ARM build; the current memory budget
does not include this gate or session envelopes.

Required host behavior: send OPEN only once for a fresh cookie. After an
ambiguous OPEN result, query session state; never resend OPEN. A matching
BOUND cookie confirms the original acceptance, while unbound/closed, mismatch,
or lost device identity abandons that attempt. Old preparation/execution
messages carry the old cookie and fail after verified fresh initialization
or after a new cookie is bound. Reusing the old cookie in a new OPEN after
reboot would defeat this isolation and is forbidden in the client design.
This is a protocol precondition, not proof that the unfinished client follows it.

Existing RDP1/RDA1/RDR1 bodies must be carried inside session-scoped requests
and responses before live use. Pure IN receipt/result messages must include
the bound cookie so a reset between transfers cannot silently recycle IDs.
Readiness/binding snapshots alone cannot stand in for this session envelope.

Actual-C tests cover zero-cookie rejection, every mismatching cookie byte,
duplicate OPEN, terminal closure, preservation of journal/ID high-water,
corrupt phases and simulated fresh-boot rejection of old-cookie operations.
Three targeted UBSan tests pass. Simulated fresh state is not live reset
evidence; no USB/device operation or installation was performed.

## Preparation receipt preserves full correlation

The C receipt encoder and Rust `PrepareRequest::decode_receipt` now share
the twenty-byte body `RDA1 | token:u32 | selector:u32 | timeout:u32 |
diagnostic_id:u32`, all little-endian. Rust validates its own requested
parameters, requires an exact echo of all twelve parameter bytes, and accepts
only diagnostic IDs 80000000..fffffffe. A receipt confirms preparation only:
it says nothing about submission, DSP completion, connection epoch or whether
the request has since expired/revoked. Replaying preparation can return the
same receipt even after terminal outcomes; the client must query the result.

The C encoder requires a coherent copied journal and leaves output unchanged
on invalid journal fields. The existing cross-language fixture now sends an
actual C receipt into Rust as well as result records. Rust tests mutate every
echo/magic byte, reject short/long bodies and invalid diagnostic IDs. All
targeted Rust codec tests and three Python integration/lifecycle tests pass.
No live USB command or device operation is performed by these tests.

This closes body-level receipt correlation, not session/reboot safety.
Receipt/result reads must be wrapped in a verified device session, and a
future dispatcher must snapshot the journal under exclusion before encoding.
The receipt encoder remains outside the ARM placement probe; no current
size/stack claim includes USB request handling or these wire encoders.

## Full-width preparation body cross-tested

`PrepareRequest::encode` in Rust and `tt_prepare_decode` in C now agree on
the sixteen-byte **body** `RDP1 | token:u32 | selector:u32 | timeout:u32`,
all little-endian. Token is nonzero, selector is below 16, and timeout is
1..7fffffff raw stock ticks. This body carries no pointer, object handle,
wire property ID or DSP opcode. Decoder rejection leaves output unchanged;
exact length is checked before data access and bytewise reads allow unaligned
USB buffers. This validates shape only: the current enabled policy must still
approve the selector, and the journal must approve token/lifecycle ordering.

The cross-language test streams 128 Rust-produced bodies into the actual C
decoder, spanning every selector, tokens with high bits and both timeout
boundaries. It also checks wrong lengths/magic, null input, invalid fields,
unaligned input and unchanged output on rejection. Rust unit tests verify
full-width encoding and reject invalid caller fields. No USB handle is opened.

This is not yet a live control-transfer command or session envelope. The
dispatcher must only decode a complete OUT data phase and must bind it to an
established session; neither RDP1 nor a host token proves device boot identity.
Receipt/status framing must echo the full token and assigned full request ID.
No retrying transport or automatic new-session behavior has been introduced.
The ARM placement budget still excludes this decoder and wire serialization.

## Journal integrated into the ARM candidate

The serialized preparation wrapper now takes `(token, timeout, selector,
internal_id_output)` and runs `tt_host_read_prepare` under the shared clock/
PRIMASK interval. The previous non-idempotent preparation entry is replaced,
not exposed alongside it. The output pointer is trusted internal storage,
not representable as a USB request field. Journal data occupies initialized
AHB `200023c4..200023d4`; Clang splits it into four local four-byte symbols.
Revocation intentionally preserves this receipt journal.

The preparation function grows from 252 to 348 bytes and its frame from 64
to 68 bytes. Combined second-bank code is **1732 bytes**, ending `10089ff4`
with **12 free**. Near code remains 2906 bytes (394 free), state grows to
816 bytes. The result encoder and future USB dispatcher are still excluded.
All relocation-dependent hook/call targets are rechecked by the combined
test; a successful link does not prove stack headroom or runtime ownership.

Artifact `/tmp/tt-ahb-state-probe.MlaQtI` hashes:

- Second code: `bbf0d7260e6a3f2f54ec3c5be0754b32438dc4291002683027298d05353f86c6`.
- Near code: `5f30e1c8ec2ac8af28653b322a7f89a050b5f1d22f107107fb27e95fa6bbc71e`.
- State: `94aed323196cab22507dd679e9d3d173521af7339ccfd52d8b3d1232361cbd9e`.

Session/restart binding and USB request/receipt framing are still required;
no policy was enabled and no firmware packaged or device accessed.

## Idempotent preparation journal implemented

`tt-read-host-transaction.h` adds a sixteen-byte journal for the latest
accepted host transaction: full 32-bit token, selector, timeout and assigned
diagnostic request ID. Under the shared reader exclusion:

- Token zero or a token older than the latest accepted token is rejected.
- An identical token/selector/timeout returns the same diagnostic ID without
  touching lifecycle, frame or original deadline, even after expiration or
  revocation. This is a receipt replay, not permission to submit again.
- Reusing a token with changed parameters is rejected.
- A newer token commits only if policy/lifecycle preparation succeeds. A BUSY
  lifecycle or invalid policy leaves journal/state/frame/output unchanged.
- Tokens never wrap. UINT32_MAX may be accepted once, then only replayed.

This is deliberately single-owner, single-session state, not a general
multi-client request cache. The host must settle the latest operation before
advancing its token; older receipts are not retained. No reset/reconnect API
is provided, and device restart/session identity remains a required protocol
gate before reusing host tokens. Lifecycle invalidation does not erase the
journal or authorize another request.

Actual-C UBSan tests cover receipt loss/replay across every non-idle phase,
unchanged deadline/frame, conflicting parameters, stale tokens, newer-token
rejection while pending, next request after expiration, terminal revocation,
and maximum-token exhaustion. Three targeted tests pass including existing
preparation and C-to-Rust result-codec tests. The journal is not yet linked
into the ARM candidate or exposed through USB; the last memory budget does
not include its state/code. Full token/ID command framing and session binding
remain to be implemented rather than truncated into wIndex.

The C snapshot was an internal struct, not a USB ABI. The new
`tt-read-result-wire.h` explicitly encodes twenty little-endian bytes:

| Offset | Bytes | Meaning |
| --- | --- | --- |
| 0 | 4 | ASCII `RDR1` |
| 4 | 4 | Lifecycle phase 0..6 |
| 8 | 4 | Diagnostic request ID 80000000..fffffffe |
| 12 | 4 | Signed DSP error, zero or negative |
| 16 | 4 | Raw scalar bits, only for COMPLETE with error zero |

Non-complete records must have zero error/value; completed errors must have
zero scalar bits. Invalid C input leaves output unchanged. Rust
`src/dsp_read.rs` rejects wrong magic, lengths, phase/ID, positive errors,
unsanitized payloads and mismatched expected request IDs. No conversion to
float/bool is done until the selected property type is known. Phase 0 is
reserved-compatible with the lifecycle enum, not a successful read.

The cross-language test compiles the actual C encoder and sends its stdout
directly into a Rust decoder executable. It covers all seven phase values
and INT32_MIN error, while Rust unit tests exercise malformed/stale records.
Neither test opens USB. Codec code is not yet linked into the ARM image, so
the last placement budget does not include serialization/command dispatch.

## Command integration decisions still required

Existing request 69 uses wValue as a 16-bit command and wIndex as a 16-bit
packet selector. A full 32-bit request ID therefore cannot simply be placed
in wIndex. Do not truncate it: that would defeat stale-response correlation.
Preparation also changes state, so blindly retrying an IN request after a
lost response could reserve another ID. No new command number, live CLI
operation or automatic retry behavior has been introduced by this codec.

The next dispatcher design must carry a full host transaction identifier,
return the assigned full diagnostic ID, make preparation retries idempotent,
and distinguish BUSY (zero published bytes) from PUBLISHED (never resend).
Polling must remain bounded and obtain a protected snapshot before encoding.
Raw handles, property IDs, addresses and opcodes must not be USB inputs;
only an approved selector and bounded timing/transaction fields are allowed.
Policy remains disabled until binding, epoch and installation gates pass.
# Stock callback admission joined offline

## Cancellation re-entry mechanism recovered (2026-08-31)

`test_reader_cancel_wake.py` pins SysTick vector 10008f3c -> 100168f5,
updater's increment/store of the counter at 10000008/+0c, and accessor
10009438 reading its low word. These are interrupt-service ticks, not a
free-running value that advances while PRIMASK masks SysTick. Frequency and
live scheduling latency remain unmeasured; no millisecond conversion claimed.

USB task's wait thunk 1008446a tail-calls semaphore wait 1001657a. That wait
stores the semaphore pointer at task+8 and has no deadline argument. Therefore
returning to that unchanged wait between cancellation steps cannot guarantee
another step without an external USB event.

Stock timed sleep 100168ac instead sets task+8=-2, stores a deadline at +20,
clears READY and pends scheduling. Its argument scaling maps fixed argument 1
to one counter tick. Tick service 100168f4 recognizes -2 and wakes the task
when signed deadline-now<=0, clearing the wait marker and setting READY. Pins
and wrap arithmetic tests establish this bounded-delay representation, not
that interrupts/tasks will be serviced on time under every hardware condition.

Integration direction: while cancellation is pending, run one guarded I/O
step, release the guard, use the aligned stock timed sleep with argument 1,
and re-enter cancellation without dispatching stale mailbox events. Only
resume ordinary semaphore waiting once the cancellation/transfer state permits
it. Preserve generation observation during the sleep and invalidate on reset
or replacement SETUP. Calling sleep while retaining PRIMASK would prevent its
own wakeup; do not nest it inside the current guarded vendor dispatcher.
If the clock stops, observation budgets alone cannot wake a sleeping task;
watchdog/fault handling remains a separate liveness gate.

Six targeted tests pass: two wake-evidence cases, cancellation I/O, decision
core and two connected-hook cases. New raw exports are
reader-wake-tick-accessor-raw.txt and reader-usb-wait-thunk-raw.txt. No payload,
device registers or installed firmware changed. Task-state interception and
timed re-entry are not yet implemented; phase 6 remains incomplete.

## Bounded cancellation I/O step (offline, 2026-08-31)

`tt-reader-cancel-io.h` joins the existing timed decision state to trusted
clock/read/write callbacks. Each valid step performs at most two clock reads,
three fixed register reads (USB0 PRIME 400061b0, FLUSH 400061b4, STATUS
400061b8), and one write of value 1 to FLUSH. Activity is masked to EP0 OUT;
no other endpoint bits are written. It never invokes stock's blocking flush
routine and never polls internally. Callbacks must be bounded; their success
and timing contracts cannot be inferred from this host-side abstraction.

Invalid/stale generation, invalid deadline/state/callbacks or exhausted budget
reject before hardware reads. Expiry is checked both before and after status
sampling, suppressing a flush if time expires while reading. A reported write
failure sets sticky FAILED; an ambiguous write must be reported as failure.
READY gets fresh activity checks and is revoked if activity reappears. Neither
READY nor FAILED authorizes descriptor reuse, freeing buffers or replacement
priming. Generation/linkage must remain serialized through sampling/action.

Four targeted tests pass: native trap-mode UBSan I/O cases, prior cancellation
decision cases, connected-hook binary test and argument model. Cases include
all activity combinations, unrelated endpoint bits, deadline crossing during
sampling, write failure, stale generations, stopped clock/budget exhaustion,
READY regression and PRIME->FLUSH->WAIT->READY across tick wrap. This adds no
code to current ARM builds yet and performs no actual MMIO or device traffic.

Next integration must supply proven clock/barriers/exclusion, allocate one
owned cancellation state and drive steps from a bounded task mechanism. It
must intercept replacement/abort before stock descriptor reuse and preserve
legacy requests. A host timeout is not cancellation completion. Phase 6 is
still incomplete; no installation occurred.

## Lower vendor hook connected in a separate offline variant (2026-08-31)

`bash tools/build_ahb_state_probe.sh --with-vendor-hook` includes the observer
variant and recompiles only the combined ELF's host object with TT_LOWER_READER.
The base bridge build runs unchanged first; its `payload.bin` is NOT the
combined firmware artifact. No packaging or installation is implied.

At lower stock hook custom_request, the new BL reaches an AHB custom-ABI shim
that reconstructs SETUP from original SP/SP+4, data from r8, actual from r7,
phase from r5 and pinned normal USB context 100059c4. It preserves r4/r5/r7/r8
and exact SP for legacy fallback, forwards six arguments through the aligned
entry, and retains the reader tri-state result. Zero alone goes to legacy
bridge/monitor. One maps to stock success r5=1; every other result maps to
stock failure r5=0 and branches directly to the original epilogue. Thus an
owned rejection cannot accidentally enter the bridge protocol. This relies
on the previously pinned normal constructor/context and lower-handler ABI;
it is not a general callback for another USB object or recovery firmware.

Build `/tmp/tt-ahb-state-probe.Czv9xv`: near 3066 (234 free), second/state
852/852, AHB 4092 at 20002400..200033fc (3076 free). AHB SHA-256
`f3d6293e760d5c78f4b82f8fd72832b0b4f40d64462964843879992112369a16`;
near SHA-256
`1e88218c9ba93925d3eeba78071ed593b0a327211292328568faa78a252da467`.
Lower shim is 34 instruction bytes plus alignment/literal, 40 total. Its
16/20-byte frame calls the six-argument wrapper with eight-aligned SP, so that
inner frame is 16 bytes: combined shim overhead is at most 36, not 40.
Known task-chain/context subtotal is therefore 120+36+248+68=472 of 768,
still not a complete stack-safety proof. No extra persistent state.

Five tests pass: vendor-hook deterministic binary/branch test, 256-case
argument/ownership model, prior observer build, session-core build and result
translation. Tests pin all new instruction bytes, bridge fallback and stock
epilogue targets; ELF has no undefined symbols or relocations. Earlier build
variants are unchanged. These are offline models/static checks, not ARM live
execution. Read policy starts empty; hooking does not enable arbitrary reads.

Live activation remains gated by EP0 prime/abort/cancellation lifetime proof,
SRAM/loader ownership, full ABI audit of remaining paths, timing and measured
boot/audio/recovery/rollback. Nothing was flashed or sent to the device.

## Observer/reset aligned C entries (2026-08-31)

Expanded observer variant now routes SETUP observation and reset's two
invalidations through AHB alignment wrappers. Each wrapper saves r4/LR,
rounds SP down to eight, calls its unchanged C helper and restores exact
SP/r4/LR. No stacked C arguments are required. Standalone observer and older
session-core build behavior are deliberately unchanged.

Build `/tmp/tt-ahb-state-probe.AladE1`: AHB code 4052 bytes, ending 200033d4
(3116 free), SHA-256
`005d0867e646db957c9b9a161ea343a89c2a8b05ae1177a5ed8d69dddd3de6cc`.
Near code 3034 (266 free), SHA-256
`6abb1c352796c09efedd90a5f6ef006160f75d6ee517d36a84ba53aa519239f2`.
Second code/state remain 852/852. A distinct near veneer is now needed for
the aligned revoke target while existing non-IRQ callers retain the original
helper veneer; relocation changes second-bank bytes without growing them.

SETUP hook remains 32 bytes, moved to 10017ec8; it still preserves APSR and
r0-r3/r12/LR before the original STR.W and branch to 100120a0. Copy entry
moves to 10017ee8. Reset remains at 10017d1c, holds its original compound
PRIMASK guard across both helper calls, restores arguments and tails to stock
11914. Binary tests pin all branches/veneers and unchanged guard/restore bytes.
Each aligned wrapper adds at most 12 stack bytes; observer chain is at most
32+12+0=44, reset invalidation chain 32+12+16=60, excluding stock ISR and
hardware/nested exception costs. The two invalidations are sequential, so
their wrapper frames are not summed together.

660 targeted tests pass: deterministic combined layout, old session-core
regression, 640 alignment cases and 18 mask cases. No device traffic, package
or flash. Other existing bridge/reply/frame C entries still require ABI audit;
this does not declare all installed calls aligned. Callback hookup, descriptor
lifetime, complete stack/timing and live SRAM ownership remain open gates.

## SETUP-copy entry alignment fixed offline (2026-08-31)

The observer variant's near `tt_probe_setup_copy_entry` now tail-branches
through its existing veneer to `tt_probe_setup_copy_aligned` at 20003398.
This 20-byte AHB wrapper saves r4/LR, rounds saved SP down to eight, calls
the unchanged three-argument C copy wrapper, and restores exact SP/r4/LR.
It requires only 8 or 12 bytes of stack depending on entry alignment. No
argument/result translation occurs. The stock BL continuation is preserved.

Build `/tmp/tt-ahb-state-probe.uC9xAn`: AHB code 4012 bytes ending 200033ac
(3156 free), SHA-256
`ecfb4560e86643646a43fdb89fe98822f188a33f14d57bc911a22b280e021b2f`.
Near remains 3026 bytes but the veneer target changes, SHA-256
`687fbb36210c35dc38c9dfa6555983863c7138906c3f847638eaa3f4c227ede6`.
Second/state remain 852/852. Existing callback wrapper and stock C helper
addresses are unchanged. Two additional alignment bytes precede the wrapper.

645 targeted cases pass: deterministic combined build, 640 alignment models
(384 callback plus 256 SETUP copy), historical session build and three USB
stack tests. Byte pins verify the near veneer and exact wrapper instructions,
including the BL to unchanged copy helper. Models cover 128 word-aligned entry
SPs and stock zero/eight return cases. They do not execute USB hardware.

This adds at most 12 bytes on the SETUP-copy chain only; it is not concurrent
with the separate vendor command callback and must not be blindly added to
that chain's maximum. Stock copy polling and its complete call-stack bound
remain separate work. IRQ observer/reset and other C-entry alignment still
need review. No firmware was packaged or flashed; this only changes the
offline hook candidate. Phase 6 and later live gates remain open.

## Aligned six-argument entry wrapper built (2026-08-31)

`tests/reader_vendor_entry.S` now links as `.ahb_adapter` in the observer
build. It preserves r4/LR, anchors original saved SP in r4, allocates two
stacked arguments and aligns outgoing SP down to eight bytes. Arguments five
and six are copied from the anchored original stack; r0-r3 remain unchanged.
It calls `tt_probe_vendor_reader`, restores SP exactly and returns through
saved LR with the tri-state result unchanged. C's preservation of r4 is an
explicit ABI prerequisite. Flags and other caller-saved registers may change.

Build `/tmp/tt-ahb-state-probe.s8WwKs`: AHB code 3990 bytes ending 20003396
(3178 free), SHA-256
`6897747352746d3d1566b5e36692a18d8472c244f5a17d4cb75aacb6f5a34d0d`.
Near/second/state remain 3026/852/852. Wrapper is 38 bytes at 20003370,
preceded by two alignment bytes. Stock helper layout and near hooks unchanged.
Wrapper stack overhead is 16 bytes for eight-aligned entry, 20 for four-aligned
entry. Combined known new-code subtotal becomes at most 268 including this
wrapper, although the C-only audit root still reports 248. Adding reviewed
120 stock caller bytes and conservative 68 context bytes gives 456 of 768,
before any lower-hook argument-reconstruction layer and remaining unknowns.

389 targeted tests pass: combined build/byte checks, 384 stack/argument models
(128 word-aligned SPs times three return values), session-core regression and
three USB stack cases. The model verifies six arguments, no overwrite of saved
state, exact SP/r4/LR restoration and tri-state return preservation. These are
model and binary-layout tests, not ARM emulation/live execution.

No installed hook or registration points to this wrapper. A lower-handler
hook must still reconstruct the original context/arguments, branch on claimed
status, translate rejection without fallback and account for its own frame.
Other existing C entry wrappers (including setup-copy paths) require their
own alignment audit; this fix does not automatically cover them. Loader,
SRAM ownership, descriptor lifetime and timing gates remain. Nothing flashed.

## PSP context cost and stock alignment (2026-08-31)

Forced Thumb recovery of previously unclassified bytes produced
`reader-context-switch-recovered.txt` and `reader-context-switch-raw.txt`.
10009160 saves MSP separately, obtains PSP and STMDB-saves r4-r11 (32 bytes)
at 1000917c, storing the resulting PSP in the task record. Restore at 1000918a
reloads MSP, restores r4-r11 from the selected record and writes PSP; it loads
LR=fffffffd before exception return. These software frames belong to the
process stack, not an ordinary C frame on the handler stack.

`reader-task-initial-frame-raw.txt` pins construction of a 64-byte initial
register image at top-64. The constructor's own 12-byte caller-stack frame
must not be added as permanent storage on the newly created task's stack.
The initial image is restored on task entry, not an additional permanent
64-byte surcharge at every later call.

Arm's [stack accounting guidance](https://developer.arm.com/community/arm-community-blogs/b/architectures-and-processors-blog/posts/how-much-stack-memory-do-i-need-for-my-arm-cortex--m-applications)
documents the eight-word basic exception frame and possible alignment word.
Using 32 hardware + 32 stock software + 4 optional padding gives a conservative
68-byte task-context allowance. Added to the 368 known call bytes, this gives
436 bytes, leaving 332 of the nominal 768 before the actual shim and remaining
unknowns. This deliberately does not claim every maximal frame co-occurs.
Handler-stack nesting/usage remains a separate MSP audit.

Important ABI finding: stock USB top 10004e6c is 4 modulo 8, and initial
saved SP top-64 is also 4 modulo 8. Constructor does not round it. Therefore
the future C adapter entry cannot assume stock entry SP is eight-aligned.
The final shim must align its outgoing C-call stack and restore exact stock
SP/arguments on return; its padding and saved registers must be budgeted.
This finding alone does not prove a cause for earlier live lockups.

22 targeted tests pass (three USB-stack cases, 18 stock-mask cases, combined
ARM regression), including original-byte pins for save/restore and initial
frame construction. No firmware payload or installed device changed. Full
stack safety, descriptor lifetime, timing and SRAM execution remain open.

## EP0 allocation and caller frames pinned (2026-08-31)

The stock EP0 task allocation is 0x300 (768) bytes at
10004b6c..10004e6c. `test_reader_usb_stack.py` pins the registration's
base/entry/size arguments, byte-count fill loop, argument forwarding through
10009328, and base+size top calculation in 10009222. This re-verifies the
earlier USB-DSP task-context finding against original image bytes rather than
assuming its table alone establishes the current budget.

New raw exports cover task prologue and the lower vendor body. Reviewed
retained frames on the existing hook route are 64 bytes for task 10012800,
24 for vendor adapter 10012f70 and 32 for handler 1000b8fc: 120 bytes total.
The phase dispatcher called at 10012eaa returns before the vendor call at
10012eca, so its temporary frame is not simultaneously retained there.
The lower handler's setup words and stacked arguments are pinned as well.

120 caller bytes plus the expanded adapter's 248 known subtotal = 368 bytes,
leaving 400 of the nominal allocation **before** an actual reader-hook shim,
startup/context requirements, exception allowance, and unresolved call-graph
edges. The current bridge wrapper's eight saved bytes cannot automatically be
treated as the size of a future shim that supplies a different argument ABI.
No claim of a 400-byte safe live margin is made. If dispatch is rebound above
the lower handler instead, its frame composition must be audited separately.

Four tests pass (two USB stack cases, stock kick, combined observer build).
No firmware bytes or hardware changed. Full-stack/latency gates stay open;
the next stack step is resolving entry/context-switch PSP/MSP accounting and
the actual eventual shim, not shrinking the task to fit these partial numbers.

## Stock kick subtree stack resolved (2026-08-31)

`reader-stock-kick-raw.txt` and `reader-stock-count-raw.txt` capture the
remaining direct stock entry/dispatch/count instructions. Reviewed chain:
1000a1e8 saves 16 bytes, calls frameless count 10014524, then POPs its frame
before tail-branching to frameless 1000a1ba. That tail-branches to queue
10084524 (16 bytes), which calls frameless list insertion 100143ca and signal
100165ce (16 bytes). Signal's mask/head/PendSV helpers are frameless. Maximum
stock subtree is therefore max(16,16+16)=32 bytes, excluding exceptions.

`tools/stock_kick_stack.py` verifies the original image SHA, frame/helper byte
pins and all 16 reviewed direct branch/call edges before supplying that cost.
Run `python3 tools/audit_reader_stack.py BUILD_DIR --stock-root .` to include
it in the compiled-frame audit. The stock kick boundary is then resolved;
largest known subtotal remains 248 bytes on the preparation chain. The kick
branch is 88+40+32+16+32=208 bytes at its stock subtree, while its submission
branch may nest other new-code helpers already covered by the audit.

23 targeted tests pass: stock kick, 18 stock-mask cases, three stack-audit
fixtures and deterministic combined build. No firmware bytes changed. These
are static stack facts, not a wall-clock bound or proof of sufficient stack
space. Upstream USB frames, exception/NMI allowance, unresolved compiler
indirect helper edges, queue/list invariants and live memory ownership remain
open. The script still reports complete_stack_bound=false explicitly.

## Stock interrupt-mask ABI verified (2026-08-31)

New `reader-stock-mask-raw.txt` records exact stock primitives at
1001640e..10016424. Entry is MRS PRIMASK; CPSID i; AND 1; XOR 1; BX LR.
Exit at 1001641e is CBZ token to return, otherwise CPSIE i then return.
The saved stock token is therefore **inverse PRIMASK**, not PRIMASK itself.
Do not interchange it with `tt_reader_enter`'s direct saved-mask value.

`test_reader_stock_mask.py` pins these original bytes against the decoded
image SHA, resolves queue entry/exit and signal thunks, and pins preservation
of tokens in queue r5 and signal r6 through nested calls. With privileged
execution and no asynchronous mask writer, outer PRIMASK=1 gives zero for
both nested stock tokens; both exits skip CPSIE. Thus these specific routines
do not break the adapter's outer exclusion interval. Neither primitive has
a stack frame or an internal wait. This removes one concrete uncertainty;
it does not prove all scheduler state invariants, NMI/DMA exclusion, descriptor
lifetime, overall timing, available stack, or live SRAM execution.

21 tests pass: 18 stock-mask byte/model cases, two task-list cases, combined
ARM regression. The model checks nesting depths 1..8 with either outer entry
mask and separate unmasked stock behavior. Model results are conditional on
the pinned instructions and stated execution prerequisites, not CPU/live
interrupt measurements. No payload or installed device was changed.

## Task preflight integrated before EXECUTE publication

Build `/tmp/tt-ahb-state-probe.xxgQsh`, observer variant: 3950 AHB code bytes,
20002400..2000336e, SHA-256
`23cf18cbcc169d11ab50499533a38099f8e8bf76eebf1a3a0673928222b375b4`.
Near/second/state remain 3026/852/852. Nine targeted tests pass (combined,
two task-list tests, session-arm, vendor-result, dispatch, three stack-audit
tests). Two combined builds agree; no undefined runtime helpers/relocations.

The real offline vendor adapter now selects list validation only for phase-2
EXECUTE, reads head at 10000060 and validates the 16-record pool under its
outer PRIMASK guard. Validation failure returns owned rejection before any
backend/ring publication. Null-terminated success proceeds to capture checks,
private snapshot, revalidation and dispatch without dropping the outer mask.
Existing submit-and-kick semantics after publication remain unchanged; this
does not replace them with retryable failure. Other raw kick entry callers
do not gain preflight protection from this adapter-local change.

Compiled scan uses a 16-step budget, range checks, UDIV/rem check for stride,
visited bitset and reconstructed next-pointer read. Tests pin invalid/cycle/
budget branches to the common rejection/restore block, and null termination
to capture validation. There is one head read plus at most 16 next reads.
Vendor stack becomes 88 bytes; known preparation-chain subtotal is now 248
and snapshot chain 220. No extra persistent allocation or near-code growth.

The preflight-to-use bound still requires no NMI/DMA/concurrent list mutation.
Submission does not intentionally alter the task links; stock scheduling
queue integrity, all task-list writers, complete stack and execution latency
need further verification. No installed hook calls this adapter yet. There
was no device traffic, flash, reset or packaging in this step; phase 6 remains
incomplete and later phase gates are unchanged.

## Stock task-pool bound and read-only preflight

New `reader-task-list-build-raw.txt` records stock 10016744..100167f0.
Byte-pinned tests against the SHA-verified original image establish the
builder's 16-record loop, 44-byte stride, pool base 10007748, list-head slot
10000060, active-count slot 10000004, and next-pointer offset 28 hex. The
signal routine 100165ce walks that next pointer until null or a matching task.
This supplies a conditional bound of at most 16 inspected tasks for an intact
list; it does not prove current live pointers or all writers preserve it.

`tt-reader-task-list.h` adds an offline read-only validation primitive:
accept only exact record starts in this fixed pool, reject repeated indices,
and perform at most 16 next-pointer reads. The callback receives reconstructed
allowed addresses only. Counts publish only on success. Native trap-mode UBSan
tests cover chain lengths 0..16, every cycle-back position at each length,
every invalid byte address around/inside the pool, invalid next pointers and
null inputs. Six tests pass including stock-byte pins, stack-audit fixtures
and the unchanged combined ARM build. Initial sanitizer linking failed because
the host lacks libubsan; using the project's existing trap-mode convention
enabled runtime checks without that shared-library dependency.

This header is not yet in the ARM kick path or installed. Integration must
read the head and validate immediately before the scheduler under a common
exclusion interval; prove NMI/DMA/other writers cannot alter links during use;
and preserve publication/teardown semantics on rejection. Other stock queue
pointers, semaphore integrity, total stack and latency remain separate gates.
The validation callback must itself be bounded and read-only. No hardware
traffic, firmware build changes, flashes or resets occurred in this step.

## Reproducible partial stack audit

`python3 tools/audit_reader_stack.py BUILD_DIR` now derives a conservative
compiled-frame subtotal from the actual disassembly and .su files. On the
3826-byte AHB build the largest known chain is vendor_reader (72), guarded
dispatch (40), reader dispatch (32), policy_prepare (72), session_matches
(16): 232 bytes. Tail-call frames are conservatively retained. This is NOT
a full stack bound: stock kick 1000a1e8, upstream USB and exception frames
remain outside it. The audit explicitly reports indirect transfers and
unknown targets, rejects recursion/nonstatic or ambiguous frame reports, and
validates zero-frame veneers before resolving them. Duplicate local helper
symbols retain all addresses and union their edges.

The current unresolved report also includes prepare's BLX r5 (static literal
20002800 contains 20002acb, pointing at the bytewise LE decoder) and a potential
tail from disassembled alignment bytes following another decoder copy. These
are deliberately not promoted to proven calls or silently discarded: this
tool lacks full instruction reachability/symbol-size/dataflow analysis.
Five tests pass (three audit fixtures, combined observer build, session-core
regression). No firmware binaries changed in this audit turn.

Existing recovered kick chain is 1000a1e8 -> 1000a1ba -> 10084524 ->
100165ce (via thunks). `tx-kick-queue-path.txt` and
`tx-kick-scheduler.txt` show the final scheduler walk advancing task+28 until
null or a matching semaphore at task+8. There is no explicit iteration budget
in that recovered routine; finite traversal depends on intact, acyclic stock
task-list invariants. PendSV publication at 10009274 does not itself wait for
a context switch, but that does not prove the entire masked chain bounded.
The new outer guard keeps interrupts masked through this chain. Before live
activation, prove task-list capacity/invariants and stack/timing, or implement
an evidence-backed bounded/deferred scheduling transaction while retaining
publish-once and teardown guarantees. Do not simply re-enable interrupts in
the middle of the current admission transaction.

Build `/tmp/tt-ahb-state-probe.VXzNFd`, `--with-setup-observer`: AHB-code
3826 bytes at 20002400..200032f2, SHA-256
`bd31a46d0a85652818f2d99a1773599cc8bf96d8301e2a725f1466b129acbbe5`.
Near/second/state remain 3026/852/852. Two repeated builds agree, no undefined
symbols or relocations. Ten targeted tests pass: the previous eight plus
vendor_result and dispatch.

Pinned stock instructions at 10012fba restore ctx+118 to ctx+2a before the
phase-2 client call. Its actual pointer is ctx+11c, reinitialized from wLength.
Phase 1 always supplies ctx+6a and actual=ctx+124, even for OUT setup.
`tt_reader_usb_callback_matches` now checks these exact scalar addresses
before dereferencing arguments. Native tests flip every uintptr bit in each
argument and reject all other tested phases, including UINT32_MAX.

`tt_probe_vendor_reader` has stock callback argument order but retains the
internal tri-state result contract. Unowned requests return 0 untouched;
owned requests with bad scalar addresses return -1 without a pointer write.
Valid addresses are followed by a saved PRIMASK guard, capture validation,
and either phase-1 dispatch or phase-2 private snapshot followed by guarded
dispatch. The nested routines restore the masked value they observed. The
phase-2 received count is supplied only after successful descriptor sampling,
not simply inferred from the stock actual pointer. ARM tests verify matching
stack-private snapshot destination and dispatch source and call ordering.

New frame 72 bytes includes 32 private bytes; sampling call chain is
72+112+20=204 bytes excluding upstream/exception frames. Compiler now shares
capture validation (16-byte frame); guarded dispatcher frame becomes 40,
not its previous 32. These functions are bounded locally but the downstream
kick chain and complete stock call stack/masked latency still require audit.

No stock vendor hook calls this adapter yet. Its tri-state rejection MUST be
translated with claimed-result handling, never fall through as stock zero.
Remaining admission gates include new SETUP/prime/abort lifetime and hardware
ABA handling, cancellation integration, SRAM ownership and loader delivery,
and live tests. Native tests cover component behavior, not execution of ARM
MMIO code or whole-controller timing. No device traffic or installation.

# Fixed-address USB sampler linked offline

Build `/tmp/tt-ahb-state-probe.bQ1rdy`, variant `--with-setup-observer`:
AHB code 3558 bytes at 20002400..200031e6, SHA-256
`a9a53a828fcc660ffe09b2af5ab2c9b2b0d67b04e6c8b7fd933a00168c49a6ad`.
Near/second/state remain 3026/852/852 bytes. No undefined symbols or
relocations remain. Initial aggregate zeroing emitted `__aeabi_memclr4`;
bounded volatile byte initialization removed that implicit runtime dependency.

`tt-reader-usb-sample.h` reads exactly three fixed software pointer locations,
rejects layout mismatch before descriptor access, then reads programmed count,
the fixed EP0 OUT dTD token and PRIME/FLUSH/STATUS/SETUPSTAT. Endpoint activity
is masked to EP0 OUT; SETUP status is conservatively retained in full. Native
tests flip every bit in each layout pointer and check exact read ordering and
unchanged output on rejection. No host address is dereferenced.

ARM `tt_probe_out_snapshot` now invokes this sampler on both sides of a bounded
16/24/32-byte private copy, under saved/restored PRIMASK. Barriers surround
sampling. Compiler stack frames are 112 bytes for snapshot, 20 for sampler,
0 for completion predicate: known chain 132 bytes excluding caller/output/
exceptions. Sampler contains no calls; combined tests pin validation before
fixed dTD read and both samples surrounding byte copying. All 8 tests pass:
usb_sample, out_snapshot, usb_layout, setup_combined, session_arm,
out_completion, captured_dispatch, ep0_length_evidence.

This does not establish DMA exclusion, descriptor lifetime/ABA prevention or
coherent stock SETUP acquisition. The caller must supply private output and
revalidate captured setup/generation at admission. The stock vendor hook is
not connected to this routine. Remaining work includes phase/prime/abort
integration, cancellation deadlines, full stack and masked-latency bounds,
SRAM ownership/loader proof and live validation. No packaging, flashing or
device traffic occurred; phase 6 remains incomplete.
