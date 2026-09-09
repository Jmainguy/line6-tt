# Additional firmware memory investigation

## Original event identity survives initialization and flush sleeps (2026-08-31)

The initializer entry now saves event serial/epoch across its C call and
returns them in r2/r3. The flush worker saves those arguments across every
helper call and sleep. Its terminal ABI is explicitly **r0=flush status,
r1=stock context, r2=original event serial, r3=original event epoch**. Both
failed initialization and completed/failed flush use that same handoff.
Previously these caller-clobbered registers were not retained through the
whole sequence; they must not be relied on in older worker artifacts.

The ARM suite now injects an active-event replacement during modeled sleep
and clobbers r2/r3 on every simulated sleep return. Terminal arguments still
identify the original event (1,9), not the replacement (2,10). Submission
ownership is retained. Flush may report DONE despite the event replacement,
which is why terminal retirement must independently resolve the saved event.
The native composed sequence adds this same replacement after DONE and
confirms that `tt_completion_retire` rejects it even with modeled quiescence.

ARM plus admission tests pass **1009 tests**, with **1152 skipped** controller
variants in non-worker fixtures. The native composed-chain regression also
passes (now eight cancellation scenarios plus the reused transmit scenarios).
The initializer entry's additional eight saved bytes raise its measured deep
path to 76 bytes at real task alignment; the worker's existing emulator stack
ceiling is still asserted. These measurements exclude actual RTOS sleep and
exception nesting. No device access or installation occurred. Phase 6 stays
open, with actual terminal retirement admission still absent from the ARM
path.

## ARM initialization now feeds bounded flush execution (2026-08-31)

The new isolated worker variant links the existing real `reader_flush_arm_probe.c`
and alignment entry at 1402e000, after the actual metadata cancellation
initialization handoff. `metadata_cancel_flush_worker.S` accepts successful
initialization only, calls the IN flush helper up to five times for the
four-observation attempt, and transfers terminal status to a separate next
stage. Failed initialization goes directly to failure; neither terminal
outcome enters stock fallback or releases submission/event ownership.

The helper executes actual ARM MMIO loads/stores against modeled registers,
including its PRIMASK guard, epoch/owner checks and bounded polling. The test
models stock sleep by returning from its real target; it is not evidence of
real RTOS wake or elapsed-time bounds. The controller and all competing
descriptor users are model assumptions, not hardware exclusion proof.

**576 worker scenarios pass** across idle, permanently busy, epoch-changing
and deadline-expiring controller models plus the existing task/identity/mask
matrix. Admitted idle cases issue one flush and reach DONE in two calls;
busy cases issue once, sleep four times, and fail on the fifth call; changed
epoch or deadline cases stop on the second call. No submission/event is
retired, no new PRIME occurs, and unrelated legacy behavior remains covered.
Only the selected IN flush bit may be written. The test's 160+alignment-byte
worker stack ceiling is an emulator bound with stubbed sleep, not a complete
stock-sleep subtree measurement.

The complete targeted run passes **866 tests**, with **864 intentionally
skipped** controller variants that do not apply to direct/initializer-only
fixtures. All section bytes reproduce across two builds. Worker code is
58 bytes; its flash-local initializer entry shrinks to 24 bytes; the existing
flush helper is 542 bytes with 36-byte state. These are isolated placements,
not a new full-candidate firmware package.

The terminal destination still stops in the harness. Retirement admission,
fresh no-reprime/attribution proof, RTOS continuation and physical flash
installation remain open. No TT request or storage write occurred. Phase 6
remains incomplete.

## ARM cancellation handoff reaches real initialization (2026-08-31)

The cancellation destination is no longer an immediate harness stop. New
`metadata_cancel_init_entry.S` aligns the handoff's original task stack and
calls `metadata_cancel_init_arm_probe.c` with context, reason and saved event
identity. The initializer rejects invalid CPU/task context and an inherited
outer PRIMASK, reacquires the shared guard, samples stock clock 10000008 and
current epoch, and invokes the existing identity-bound cancellation admission.
It writes only the existing attempt at 2000d694..2000d6b8, then restores the
incoming mask. Both result paths branch to a separate next-stage destination,
never stock completion fallback.

This isolated experiment uses a provisional budget of **10 raw clock units
and four observations**, not a measured millisecond deadline or production
tuning. Code sizes: decision464, route126, initializer544, aligned initializer
entry34, stock patch4 and near veneer8. The route shrank by ten bytes because
the real initializer entry is flash-local and no longer needs its old absolute
handoff veneer. No additional SRAM state is allocated.

The ARM harness now traverses stock branch -> near veneer -> route -> real
initializer entry -> actual C initialization. The stop at 10001020 is after
initialization and checks its returned status. Pending/stale/unaccounted but
correctly bound completions initialize only from an unmasked valid task;
wrong owner, absent binding, still-ARMED submission, invalid execution context
and inherited mask retain the zero attempt. Writes occur under PRIMASK=1;
submission/event state remains unchanged and no MMIO writes are allowed.

Compiler frames are initializer40 plus validator16 bytes, with entry8/12.
The measured deepest initialized path is **68 additional bytes** at the real
word-aligned task SP, giving a **132-byte known subtotal** with the stock
64-byte task frame. Exact SP/store bounds are asserted, not only a lower
bound. The ARM and native cancellation-chain suites pass **289 tests**.

Flush execution, separately proven controller ownership/no-reprime exclusion,
retirement, deadline tuning and subsequent task continuation remain open.
The post-initialization destination is still a harness stop. This is not a
full-candidate package or installed worker, and no TT access occurred. Phase 6
remains incomplete.

## Native metadata cancellation sequence composed end-to-end (2026-08-31)

`tests/metadata_cancel_chain_test.c` now composes the actual policy helpers:
metadata descriptor submission and one-time accounting, attributed completion
publication-before-W1C, event claim, SETUP epoch change, cancellation decision,
saved-identity admission, bounded owned flush, and separately authorized
completion retirement. It reuses the existing deterministic transmit fixture
and executes its 23 scenarios before seven new cancellation-chain scenarios.

The successful modeled sequence issues one metadata PRIME and one flush,
acknowledges only the selected IN completion bit, preserves the OUT pending
bit, and retires the bound event/submission exactly once. Replay cannot
initialize another attempt. Flush timeout, write failure, changed epoch and
replaced active event retain ownership. Renewed PRIME activity after a DONE
flush vetoes retirement rather than treating that historical result as
permanent quiescence. All flush loops terminate within five test turns using
the four-observation budget.

The controller model explicitly owns all descriptor actors and completion
attribution, with no asynchronous stock re-prime. Its flag-based retirement
permission is valid only within that model; it does not create the missing
physical quiescence/exclusion proof. Worker scheduling, actual clocks, ARM
binding and task continuation remain unimplemented. The cancellation-chain,
admission and completion-decision pytest suites pass **3 tests** with their
internal scenario matrices and UBSan enabled.

No firmware or device state changed. Phase 6 remains open; the next ARM worker
integration must preserve these ownership/failure outcomes rather than assume
a flush success alone permits release.

## Cancellation handoff carries guarded identity (2026-08-31)

The completion route now snapshots the active event's serial and epoch under
its guard, before restoring PRIMASK. It replaces the saved caller-clobbered
r2/r3 values with this snapshot, so cancellation receives
`(context, reason=2, event_serial, event_epoch)` on the original task stack.
This is an untrusted-for-I/O identity snapshot, not new hardware authority.
The route is **136 bytes**, with decision464, patch4 and veneer8 unchanged;
the existing measured stack depth remains unchanged.

`firmware/tt-metadata-cancel-admission.h` connects that handoff to the existing
one-shot bounded flush initializer. Under a reacquired caller guard it
resolves the exact saved IN event against the active claim/binding, then
requires the submission token to match metadata publication and observer
identity. Only then does it call `tt_owned_flush_begin` with a current epoch,
clock and budget supplied by the admitted owner. A later bus epoch can cancel
an older retained submission, but a replacement active event cannot retarget
the attempt. Initialization performs no MMIO, releases nothing and cannot be
repeated to extend its budget. Older stock transfers without this metadata
identity deliberately fail admission and retain their unresolved ownership.

The native UBSan suite checks 26 epoch/fault combinations, including replaced
active event, wrong saved identity, missing binding, wrong owner/publication,
invalid reason/context/budget and replay. ARM route tests now assert the
handoff registers as well as stack/mask/state preservation. The two suites
pass **289 tests**. Replacement-after-handoff rejection is currently native
policy evidence, not a simulated asynchronous hardware interrupt.

The worker still needs ARM binding, actual clock/budget selection, task
continuation and separately established no-reprime/controller ownership
before flush I/O. Initializing an attempt does not close those gates. The
cancel destination remains the harness stop; no TT access or image write
occurred. Phase 6 remains open.

## Completion-route stack measured on stock USB stack (2026-08-31)

The completion ARM harness now uses the actual USB task stack region
10004b6c..10004e6c rather than unrelated SRAM at 10007000. Pinned stock
prologue bytes at 10012800 save nine registers (36 bytes) and reserve 28
bytes, giving a **64-byte** frame and real post-prologue SP **10004e2c**.
An alternate eight-byte-aligned SP is also exercised.

Compiler stack records pin the completion decision to **20 bytes**. Per-
instruction SP tracking and stack-store checks measure the complete tested
route at **60 bytes** from an eight-byte-aligned SP and **64 bytes** from
the real word-aligned SP. This includes its saved registers, alignment gap
and decision call. The lowest real-path SP is **10004dec**, above the
stock stack base. The known tested task-frame-plus-route subtotal is thus
**128 bytes**, not a complete whole-task bound or 640 bytes of spare memory.

The stock class dispatcher 10012656 now executes from original bytes with
an empty callback list; its earlier return-value spy was removed. Direct
unadapted tests measure its 32-byte frame as their maximum. The legacy
vendor callback and final IN wrapper are still spies, and the cancellation
destination remains a harness stop. Consequently arbitrary callback stack
use, a real cancellation worker, scheduler/exception nesting and other USB
task branches remain outside the measured subtotal.

All **289 tests pass**, with every stack write bounded to the real stack,
only expected stock cursor/count writes permitted elsewhere, and existing
submission/event/mask/return assertions retained. No firmware placement or
device access changed. Phase 6 remains open.

## Completion route now owns and restores its guard (2026-08-31)

The isolated completion route now saves incoming PRIMASK in callee-saved r6,
acquires the shared guard, calls the decision, and executes DMB plus exact
mask restoration before every destination. The original caller register r6
and exact stack are restored afterward. Thus normal unmasked task entry
reaches a cancellation handoff with interrupts enabled; nested masked entry
retains its original outer mask, rather than inventing permission to enable
interrupts. The legacy callback also sees its original mask.

The decision validates thread mode, privileged CONTROL, zero BASEPRI and
FAULTMASK, then current-task index below sixteen and equal to registered USB
task ID. These checks happen under the shared guard before metadata reads.
The assembly route still requires a privileged stock-task entry: its initial
mask manipulation is not a general unprivileged admission mechanism.

Decision code is now **464 bytes**, route including veneers **120 bytes**;
patch4 and near veneer8 remain unchanged. The real patch/veneer ARM suite
now checks both input masks, both stack alignments, three observer results,
valid/legacy/cancellation states, wrong task, exception mode, BASEPRI and
FAULTMASK. Native plus ARM suites pass **289 tests**. Cancellation and legacy
destinations assert their incoming mask was restored; retained submission
and event state remain byte-identical for these fixtures.

Guard release creates a deliberate revalidation boundary, not permission to
perform I/O from the earlier decision. The future cancellation worker must
reacquire and verify identity, pending flags and epoch; an inherited outer
mask still forbids sleep. The cancellation target remains a harness stop.
No stock image, full candidate or device state was changed; this is isolated
integration evidence, not live validation. Phase 6 remains open.

## Real stock-site branch and near veneer tested offline (2026-08-31)

`tests/metadata_completion_patch.S` replaces the prior emulator PC redirect
with an assembled four-byte branch at **10012f1c** and an eight-byte literal
PC-load veneer at **10017fe8**. The veneer points to Thumb route 1402e601,
so neither branch range nor a scratch register is assumed. Exact changes:

- Stock site (decoded image-0 offset **a07c**): original `03 21 20 46`
  (`movs r1,#3; mov r0,r4`), candidate `05 f0 64 b8`
  (`b.w 10017fe8`). Restoring the four original bytes rolls back this site.
- Near veneer: `df f8 00 f0 01 e6 02 14`, occupying 10017fe8..10017ff0.
  This is a new allocation in the offline layout, **not** stock padding with
  a known original value. Rollback requires the exact previous complete image
  or installed-region backup. The older installed bridge uses this tail
  differently; do not overlay these bytes onto it.

Linker assertions pin section sizes and the local-SRAM ceiling. Two isolated
builds reproduce all four sections with no undefined symbols. Tests verify
the branch target, Thumb literal, original instruction bytes and unchanged
adjacent stock instructions. The emulator loads the real patch and veneer;
its former redirect at 10012f1c has been removed. The direct/routed ARM and
native suites still pass **97 tests**, including cancellation, legacy and
word/eight-byte incoming stack alignment cases.

Section sizes remain decision404 + route92 + patch4 + veneer8 bytes. Section
extraction avoids manufacturing a giant flat binary across disjoint RAM and
flash addresses. Patch SHA-256:
`473c3cc2dfe247491d79821df79bf2dd5302da1fb3c2548b8388f7f56f11eb47`;
veneer SHA-256:
`abba8cdd3790c72a6b0e49bf74b099c89c3eb92a92586c7e68871f6e4ce14ce5`.

This is still an isolated test link. Full-candidate overlap validation,
outer task/guard admission, a real cancellation destination, flash delivery
and rollback remain prerequisites. Cancellation still stops at a harness
destination, not an implemented worker. No image or physical device was
patched. Phase 6 remains open.

## Separate completion-cancellation routing in ARM harness (2026-08-31)

`tests/metadata_completion_route.S` supplies an offline task-side route for
the boundary at 10012f1c, before the original phase-3 vendor call. It saves
the caller registers, aligns the decision call to eight bytes, and restores
the exact original task stack before choosing a destination:

- LEGACY executes the original callback with context/phase 3, then resumes
  stock return handling at 10012f22.
- COMPLETE supplies stock result 1 and resumes that same handling.
- CANCEL or any unexpected decision branches to a separate required
  cancellation continuation with context and cancellation code 2. It does
  not enter stock return handling, stall, transmit or release ownership.

The route section is **92 bytes**, including two absolute long-call veneers,
at isolated address 1402e600. The unchanged decision is 404 bytes. The
860-byte flat binary includes the deliberate gap between these sections;
it is not 860 bytes of executable instructions. Register-save/alignment
overhead is 40 or 44 bytes before the decision's own stack usage.

The ARM suite now covers direct versus routed execution, both incoming SP
alignments, three observer states, seven owned conditions and unrelated
legacy traffic. **97 tests pass** including the native policy suite.
All routed invalid cases reach the cancellation destination with no stock
transmit call and unchanged submission/event state; valid cases suppress
fallback, while unrelated traffic invokes the original callback. The route
asserts eight-byte C-call alignment; direct mode remains a characterization
of the unsafe unadapted path, not an approved calling convention.

Important limit: the test injects the route at the stock boundary using the
emulator; no actual branch patch or near veneer is installed. The destination
10001020 is a harness stop, NOT an implemented cancellation worker. An outer
admitted owner must retain the original interrupt-mask token and manage it
on handoff: the existing cancellation worker rejects an outer mask because
it may sleep. Real cancellation/retirement admission, task wake/continuation,
full linked placement and live validation remain outstanding. No TT access
or storage write occurred. Phase 6 remains open.

## ARM completion decision exercised with stock continuation (2026-08-31)

The isolated `metadata_completion_arm_probe.c` binds the completion decision
to the current candidate's publication, setup, submission, claimed-event,
binding and observer addresses. It reads actual context cursor/count and
SETUPSTAT under a caller-held PRIMASK guard. It rejects a foreign context or
missing mask; task/privilege admission and continuous exclusion through the
eventual routing adapter remain caller obligations. It does not acquire or
release the guard and is NOT a safe stock vendor callback.

Two ARM builds reproduce the same **404-byte** code at experimental address
1402e300 with no undefined symbols. This isolated placement does not add it
to the full candidate or authorize installation. All mutable state stays in
existing SRAM; emulated flash is read/execute-only.

`test_metadata_completion_arm.py` executes this compiled decision through
the actual stock phase-3 indirect call and subsequent instructions. Twenty-one
cases cover historical observer WAIT/ACTIVE/COMPLETION and valid, stale,
pending-SETUP, unbound, still-ARMED, wrong-owner and unaccounted states. Only
the unrelated class dispatcher and final stock transmit wrapper are spies.
Valid cases return 1 and suppress fallback. Invalid cases return CANCEL=2
and deliberately demonstrate that directly returning it to stock **does**
invoke the transmit wrapper. This negative behavior is a regression target,
not an accepted production integration.

ARM plus native completion suites pass **22 tests**. A routing adapter must
intercept CANCEL before stock's 10012f22 return handling and preserve the
owned cancellation event/state until separately authorized retirement. No
live callback or stock instruction was patched. No device access occurred;
Phase 6 remains incomplete.

## Lifecycle-bound metadata completion decision (2026-08-31)

`firmware/tt-metadata-completion-decision.h` now distinguishes unrelated
traffic, a valid owned metadata completion, and claimed cancellation. It
requires exact context/setup/phase 3, consumed publication, current captured
generation without pending SETUP, already-accounted cursor/count, and an
actual claimed IN completion resolving through submission/event binding.
The resolved token must match the metadata observer's owner and publication
generation. A matching request alone or remaining=0 cannot claim completion.

An independently bound DONE completion supersedes historical observer WAIT
or ACTIVE results; observer CANCEL/FAILED are rejected. Re-evaluation is
idempotent while binding remains live, and retirement makes it fail closed.
The decision does not acknowledge, retire or free anything, and grants no
MMIO authority. Existing validators retain their sticky corruption behavior.

The native UBSan test exercises 100 observer/fault combinations, repeated
evaluation, explicit retirement, unrelated requests and null inputs. A test
initially changed a token serial beyond the submission high-water and
incorrectly expected no mutation: the existing validator correctly poisoned
that malformed state. The wrong-owner fixture now keeps a valid high-water
so it tests identity rejection separately. A compiler signedness warning in
the expected enum was also corrected. The decision, accounting and stock
continuation suites pass **63 tests**.

This is not yet an ARM-linked callback or stock patch. COMPLETE may map to
stock phase-3 success 1 only inside the eventual guarded adapter; CANCEL's
numeric value must NEVER be returned directly to stock (the demonstrated
fallback would prime again). Cancellation routing, event ingress attribution,
common exclusion and retirement admission still require integration. No
device access or firmware installation occurred; Phase 6 remains open.

## Additional IN caller resolved to registered class handler (2026-08-31)

The 1000c330 call belongs to handler **1000c218**, not an unidentified
background producer. Registration site 1000c4de passes literal Thumb pointer
1000c219 and its object to 10013146. The registrar installs them into the
callback/object arrays consumed synchronously by dispatcher 10012656,
which is called from USB task 10012800. Raw instructions and actual ARM
registration/dispatch execution now pin this path; the earlier Ghidra
missing-function result was a database coverage limitation.

Tests execute first/last registration slots, class versus vendor type and
phases 1/3, using only a low-level transmit spy. The phase-1 class current
frequency query submits 48000; vendor and phase-3 cases remain unclaimed.
This is reported firmware data, not a live clock measurement. Nine new tests
and the previous caller/continuation suite pass **70 cases**. See
`PHASE6-EP0-IN-OWNERSHIP.md` for exact addresses and artifacts.

The recovered path is task-mediated, but alternate indirect callers and
previous stock-transfer retirement are not globally excluded. Phase 6 stays
open; no hook, device request, reset or storage write occurred.

## IN ownership audit finds additional caller and zero-length fallback (2026-08-31)

`PHASE6-EP0-IN-OWNERSHIP.md` records eight direct BL/B.W sites into the
status/data helpers and IN wrapper across primary plus secondary code.
The additional data-helper call at **1000c330** is confirmed raw code outside
the USB task function; its enclosing callback/registration context is not yet
resolved. A single patch at 10012df8 is therefore not a universal stock-IN
ownership boundary.

Sixty actual-stock ARM continuation cases confirm **remaining=0 does not
prevent another call into 10011fd8**. At phase-3 completion, when dispatcher
10012656 returns zero, only vendor result exactly one suppresses the fallback
at 10012f2e. Absent/zero/other vendor results still invoke the data helper,
including a zero-length transfer. Thus metadata accounting alone is not
enough; lifecycle-aware phase-3 claiming is required as well as phase-1
admission. Internal task-action enum values must not leak into this ABI.

The new scanner/raw-evidence and completion tests plus the prior phase-1
prime-before-stall tests pass **102 cases**. Callback/transmit effects are
spies, not physical DMA evidence. No firmware hook, device request or storage
write occurred. Phase 6 remains open.

## Combined metadata/flush flash layout reclaims SRAM (2026-08-31)

New opt-in `build_ahb_state_probe.sh --with-spifi-metadata-flush` extends
the metadata-task-entry layout with flush code at **1402e000..1402e21e**.
This resolves the address conflict between the old flash-flush experiment
and metadata observer at 1402d100. The flush section grows from 532 to
542 bytes due to its ten-byte long-call veneer to stock sleep 100168ac.
Its mutable 36-byte state remains at 2000d694..2000d6b8. The former code
range **2000d480..2000d694 (532 bytes)** is now unallocated in this candidate;
no new object occupies it. Flash has 7,650 suffix bytes remaining (7,648
after four-byte alignment). No installed memory ownership is inferred.

The new linker symbol TT_METADATA_FLUSH_SPIFI has separate placement from
TT_SPIFI_FLUSH. Assertions require the full metadata entry, reject the
conflicting old variant, and bound entry/flush separation and flash ceiling.
The existing default and old flash-only variants remain unchanged.

`test_metadata_flush_relocation.py` compares two full builds for exact binary
reproducibility and compares against the metadata-task-entry baseline: every
other extracted binary, including hooks, metadata code and mutable state,
is byte-identical. It verifies the relocated entry, no unresolved globals
or relocations, and no allocated section in the reclaimed range. A combined
flash-only byte layout also passes the in-memory stock-secondary extension
probe; this is explicitly not a combined firmware installer.

The existing ARM capture-chain suite now covers SRAM, old flash-only, and
metadata-plus-flash layouts: **235 tests pass** including the relocation test.
The new layout contributes 78 execution cases for initializer/flush/capture,
publication-before-W1C, failure handling, alignment, claims and separately
authorized retirement. Relocated flash is read/execute-only in Unicorn; the
actual long-call veneer executes. USB registers and RTOS wake/sleep remain
modeled/stubbed, not hardware observations. The chain fixture loads its
relevant sections, not concurrent metadata traffic.

Reproduction:
`/tmp/line6-tt-pytest.2lRt3r/bin/python -m pytest -q -p no:cacheprovider
tests/test_metadata_flush_relocation.py tests/test_reader_capture_chain_emulation.py`

Initial build directory: `/tmp/tt-ahb-state-probe.UgCvBn`.
Relocated `spifi-flush.bin` SHA-256:
`c51b4e3b281cba895f599f4c0fbfcd49b9c2fc73f62fe5b6d7f0ec228fb9d4d5`.

Phase 6 remains open. U6 capacity/sector ownership, mapped flash execution,
installation and interrupted-update recovery are still unproved. Stock USB
binding also still needs real quiescence/retirement admission and bounded
continuation. No device request, reset, flash operation or SD write occurred.

## Retirement audit: software-idle veto, not hardware authority (2026-08-31)

Inspection of `tt-reader-flush-capture.h` and `tt-reader-completion-ack.h`
confirms that both require externally established quiescence and attribution.
Neither produces permission to reuse EP0 from an idle software slot. The
stock IN wrapper still has data and zero-length status callers (100127d2 and
100127c8); those are not yet universally tracked by custom submission state.
Consequently the eventual stock binding must not substitute a constant one,
task-ID match or empty custom slot for `owned_quiescent`.

`firmware/tt-metadata-software-idle.h` adds a bounded **veto only**. It rejects
an occupied IN slot, outstanding IN completion binding, active or queued IN
completion event (code3), and malformed event identities/order. It inspects at
most eight queued records under the shared guard. Unrelated OUT ownership and
OUT completion work do not by themselves block this IN-specific check. A pass
does not establish controller/DMA inactivity, no-reprime exclusion, pending
interrupt attribution or startup initialization.

Native UBSan/trap tests cover every ring head and count, IN completion and
malformed identity at every queued position, active claims, occupied
PREPARED/ARMED/DONE slots, release, outstanding binding, unrelated OUT state,
invalid queue count, partial active record and null inputs. The four targeted
native suites (idle/accounting/transmit/observer) pass. This helper is not yet
ARM-linked or used to grant live access; it deliberately does not return or
mint a hardware ownership token.

Remaining binding work must prove previous stock/control transfer retirement
and integrate this software check with hardware quiescence and common task/IRQ
exclusion. No stock hook, device request, flash operation or SD write occurred.
Phase 6 remains open; independent offline work remains available.

## Word-aligned task-entry bridge linked and tested (2026-08-31)

`tests/metadata_task_entry.S` adds a **38-byte** six-argument entry bridge at
**1402df00..1402df26**, enabled by `--with-spifi-metadata-task-entry`. It saves
r4/LR, reserves outgoing timeout/step arguments, aligns SP to eight bytes,
calls the joined entry, and restores the exact original SP/r4 and return
address. It neither invents ownership/budget inputs nor changes the task-action
result. It is **not** a drop-in replacement for the stock one-argument call.

Two complete builds reproduce every binary; against the prior fixed-I/O
candidate, only the entry binary is added. Forty full-linked cases run real
fixed I/O from SP alignment 0 or 4 with both input masks and ten transfer/
cancellation/legacy conditions. Tests verify forwarded stack arguments,
eight-byte C/callback alignment, restored r4–r11/SP/PRIMASK, field accounting,
descriptor writes and at most one PRIME. **All 40 aligned-entry tests pass.**
The additional frame is 16 or 20 bytes, yielding a **176–180-byte** known
subtree including callbacks, before the stock caller and exception nesting.

The eventual stock call-site adapter must still obtain proved ownership and
budgets, supply this six-argument ABI, preserve legacy helper behavior, and
route claimed actions through observation/completion/cancellation. No stock
call-site bytes were patched and no live traffic, flash or SD write occurred.
Phase 6 and installation/recovery gates remain open.

## Joined entry rejects invalid processor/task contexts (2026-08-31)

The joined task-start entry now checks IPSR=0, privileged CONTROL and zero
BASEPRI/FAULTMASK before acquiring its mask. Under the saved-mask guard it
reads stock current-task index **10007744** and registered USB-task ID
**10004b5c**, requiring equality and index below sixteen before reading setup
or invoking transmit. This follows the existing admitted-flush task checks.
Both incoming PRIMASK values remain supported for nested shared exclusion.
These checks identify an execution context; they do not prove exclusive DMA
ownership, quiescence or retirement of previous transfers.

The entry is now **220 bytes**, occupying 1402dc00..1402dcdc, still before I/O
at 1402dd00. Its frame remains 48 bytes and the known subtree with actual I/O
remains 160 bytes. Fourteen new ARM admission cases cover handler/unprivileged
mode, BASEPRI/FAULTMASK, other task, index16 and UINT32_MAX across both input
masks. Processor-mode rejection executes no mask-changing instructions and
does not access task/context state; task-ID rejection reads only the two ID
words under the mask. Valid fixtures now explicitly initialize both IDs to 3.

An unprivileged Unicorn PRIMASK register-view assertion initially failed:
the debugger exposes zero after changing privilege. The test now compares the
pre-execution view and verifies that rejection never executes CPSID/MSR; it
does not misrepresent that view as proof of the hidden hardware mask value.
Joined execution, admission and full-linked fixed-I/O regressions pass
**56 tests**, including repeated full builds and older-section preservation.

No stock call-site is patched. Next remains call-site ABI and bounded task
continuation/cancellation routing, with ownership, total task stack and
external-flash installation gates outstanding. No TT requests, flashes or SD
writes occurred; Phase 6 is open.

## Full-linked joined path executes real fixed I/O (2026-08-31)

New offline option `--with-spifi-metadata-task-io` extends accounting with
task-start **1402dc00..1402dca4** (164 bytes) and fixed I/O/table
**1402dd00..1402de5c** (348 bytes). All earlier binary sections remain unchanged;
two complete builds reproduce every section with no undefined symbols. No
additional SRAM state is allocated. Linker assertions bound each new section.

`tests/test_metadata_task_fixed_io.py` executes the full-linked start,
transmit, accounting and actual I/O functions at their linked addresses.
There are **no read/write/clock/barrier callback spies**: the ARM loads and
stores run against mapped emulator memory. The only injected behavior is
controller state transitions after PRIME, pending SETUP events and fixture
initialization. Real SPIFI fetch timing, peripheral bus stalls and DMA are not
emulated or proved by this test.

Twenty cases cover both saved masks and active/wait/completion/failed prime,
SETUP during descriptor writes, after PRIME or before accounting, preexisting
busy state, legacy traffic and absent ownership. They verify exact dTD/QH
contents, at most one endpoint-only PRIME store, masked/aligned callback entry,
cursor/count outcomes, unchanged legacy I/O, retained state write bounds and
restored SP/mask. A frozen stock tick fixture still returns on a pending PRIME
without polling. **All 20 integrated tests pass.** The complete known subtree
bound including actual callback frames is **160 bytes**: start48 + transmit96
+ write16, before stock caller/frame alignment and exception nesting.

The routine still receives caller-supplied ownership evidence; the tests do
not prove admission from the real USB task. No stock call site is patched.
Next is the exact stock-entry ABI and lifecycle routing for pending/completed/
cancelled transfers, followed by physical ownership, stack and installation
audits. External-flash capacity/install/recovery remain gates. No TT requests,
flash writes or SD writes occurred; Phase 6 is open.

## Fixed transmit I/O callbacks implemented and ARM-tested (2026-08-31)

`tests/metadata_transmit_io_probe.c` implements constrained callbacks and a
constant I/O table. Reads permit only the five required USB status registers,
the two stock descriptor/QH-base fields and EP0 IN QH token. Writes permit
only the eight fixed metadata dTD words, QH link/token and EP0 IN PRIME bit;
fixed values are validated, and QH token writes must keep bits 6/7 clear.
There is no arbitrary address forwarding. Reads/writes require the fixed USB
context and PRIMASK=1; these checks are not proof of caller/task ownership.
Unrecognized reads return UINT32_MAX without access; rejected writes return
zero. A successful write return means a store was issued, not acknowledged.

The clock callback reads stock low-word counter **10000008**, as pinned in
`PHASE6-STOCK-CLOCK.md` and `test_stock_clock_evidence.py`. It is a software
SysTick counter, not a free-running wall clock: interrupt masking may stop
advancement. Bounded instructions/step budgets remain necessary. Direct
volatile accesses have no bus-fault recovery, and bus/DMA latency is not proved.

The isolated callback/table image is **348 bytes**, reproducible across two
builds with no unresolved symbols. Compiler frames are read8/write16/now0/
barrier0 bytes. Twenty-six ARM cases check every allowed address, malformed
values, alignment/outside addresses, wrong context/mask and clock access.
Tests execute real loads/stores against mapped emulator memory, not real USB
hardware. Together with clock evidence, joined task and native TX tests,
**50 tests pass**.

Next is linking these callbacks into the complete joined path and testing
actual load/store sequencing there, then stock call-site/lifecycle routing.
The table is not installed or currently used by a live caller. No TT traffic,
flash operation or SD write occurred; Phase 6 and installation gates stay open.

## Joined ARM task-start guard tested (2026-08-31)

`tests/metadata_task_start_probe.c` joins the separately compiled transmit and
accounting adapters under one saved/restored PRIMASK interval. It rejects a
foreign context, classifies the actual request/command namespace, validates
the exact metadata setup and initial cursor/count, then calls transmit and
accounting without releasing the guard. A claimed transfer cannot return
LEGACY even if task setup fields unexpectedly change before accounting.
Timeout/step budgets and trusted I/O remain explicit caller inputs.

An isolated composed linker places start at **1402dc00**, **164 bytes**, alongside
the unchanged 1,184-byte transmit and 336-byte accounting sections. Repeated
builds match bytes/stack reports with no unresolved symbols. Start's frame is
48 bytes, yielding **152 bytes known nested stack** (48 + transmit96 + validator8)
before real callbacks, stock caller alignment/frames and exceptions. Nested
accounting saves/restores the already-disabled mask; the outer entry restores
the original mask only after accounting is finished.

Twenty-two joined ARM cases cover both saved masks, success/wait/completion,
post-prime SETUP, SETUP immediately before accounting, unexpected namespace
replacement, absent ownership, unclaimed/malformed/replayed input and partial
descriptor write failure. All I/O callbacks and accounting execute masked;
callbacks are eight-byte stack aligned; claimed failures retain fields and
never reach legacy fallback. Tests verify bounded writes and at most one PRIME.
Together with native accounting/transmit and pinned stock-prime regressions,
**65 tests pass**. Callbacks and injected controller events remain fixtures.

The composed start routine is not yet included in the full-candidate build
and no stock call-site is patched. Next is a call-site ABI wrapper and routing
each task action into observation/completion/cancellation without stock
double-prime; actual entry ownership proof, complete stack accounting and
external-flash installation/recovery remain required. No TT request, flash
write or SD operation occurred; Phase 6 remains open.

## Accounting adapter linked into complete candidate (2026-08-31)

New offline option `--with-spifi-metadata-task-account` extends the transmit
candidate with the 336-byte accounting adapter at **1402da00..1402db50**.
Linker assertions require the transmit variant, prevent transmit/accounting
overlap and bound the external-flash tail. No new SRAM state is allocated.
The full-linked entry retains its measured 20-byte stack frame.

Tests compare the prior transmit build with two complete accounting builds:
only `metadata-task-account.bin` is added, every old binary is unchanged, and
all repeated section bytes match. No undefined symbols remain. The tests pin
all six linked entry/state addresses, then run the same 84 field-update,
namespace, identity, pending-SETUP and saved-mask cases with the full-linked
adapter as with the isolated one. With the native accounting policy test,
**169 tests pass**. Controller status and state initialization remain fixtures,
not a live lifetime/ownership proof.

This links the adapter but does not patch 10012df8 or choose a stock task
continuation. The task wrapper must still retain shared exclusion across TX
and accounting, preserve unclaimed stock handling, and route WAIT/submitted/
completion/cancel outcomes through bounded observation and retirement without
a second stock prime. The wrapper's additional frame/alignment and real
callback costs must enter the complete stack audit. External-flash install,
recovery and actual boot initialization are also unproved. No device request,
flash operation or SD write occurred; Phase 6 remains open.

## Fixed-address ARM task accounting adapter verified (2026-08-31)

`tests/metadata_task_account_arm_probe.c` implements a two-argument adapter
(context, TX result). It rejects a foreign context before dereferencing it,
saves/restores PRIMASK, reads the actual setup words and pending SETUP, calls
the accounting policy against existing state symbols, and updates the stock
cursor/count at **10005ae4/10005ae8** under the mask. A DMB precedes mask
restoration. This local guard does not prove continuous ownership from the
earlier TX operation; the eventual caller must preserve the shared exclusion
across both operations.

The isolated linker uses the full candidate's publication 20003ff8,
epoch/capture 200023e8/200023ec, submission 20003cac and observer 10017fd0.
Code at synthetic **1402da00** is **336 bytes**, with a **20-byte** compiler
stack frame and no unresolved symbols. Two builds reproduce bytes and stack
reports. This code has not yet been added to the full-candidate build.

Eighty-four ARM cases cover six TX results, seven context/namespace/state
conditions and both saved masks. They verify task actions, exact four-byte
cursor/two-byte count writes, unchanged adjacent bytes and submission state,
masked MMIO reads, no context reads on foreign-context rejection, and restored
SP/mask. The first accepted-path test incorrectly required C source store
order; disassembly execution writes count before cursor. The assertion now
checks both writes and their exclusion rather than an unsupported ordering
requirement. These are CPU-owned fields, not the DMA dTD/QH publication.

With native accounting/transmit and pinned stock-prime tests, **127 tests
pass**. Full task wrapper, scheduling/continuation rules, combined stack,
hardware ownership and external-flash installation remain open. No stock
call-site patch, TT request, flash write or SD write occurred; Phase 6 is open.

## Task byte-accounting and no-fallback contract implemented (2026-08-31)

`firmware/tt-metadata-task-accounting.h` defines an offline task-side contract
for the metadata data-prime interception. Only a different request/command
namespace returns LEGACY. Once request 69/command 2a is claimed, malformed
arguments, failed TX, lost identity or inconsistent accounting return CANCEL;
none can fall through to stock transmit. CANCEL is a scheduling obligation,
not permission to stall/flush/free or jump directly to a stock continuation.

For WAIT/ACTIVE/COMPLETION TX results, the helper requires the exact setup,
context, consumed publication, matching current capture, no pending SETUP,
ARMED IN submission and matching observer identity/result. Starting cursor
10005a2e/count20 then become cursor10005a42/count0 exactly once. This records
**bytes queued**, not bytes delivered; WAIT still means PRIME was issued.
The action distinguishes further observation, submitted transfer and pending
completion attribution. Repeated accounting fails without a second advance.
Invalid cases leave the cursor/count unchanged, retaining ownership for
cancellation. Caller-proved field addresses, ownership and exclusion remain
prerequisites; no actual context pointer adapter or stock hook is installed.

Native UBSan/trap coverage checks six TX-result values against twelve field,
setup, epoch, ownership and observer cases; every other 8-bit request and
command leaves the metadata pointers uninspected. The existing transmit fault
test now feeds its actual resulting state into accounting for all 23 scenarios.
With stock post-vendor behavior, publication and observer tests, **46 tests
pass**. The initial test compilation failed on an aggregate initializer's
missing-braces warning; it was corrected without relaxing compiler warnings.

Next: ARM task adapter/wrapper, exact stock continuation and completion/cancel
scheduling with no double-prime, then complete stack and live ownership proofs.
No call-site patch, USB request, flash operation or SD write occurred. Phase 6
and external-flash installation gates remain open.

## Transmit-start linked in full SPIFI candidate (2026-08-31)

`--with-spifi-metadata-transmit` extends the observer candidate with the
1,184-byte transmit routine and its private compiled helpers at
**1402d400..1402d8a0**. The observer remains at 1402d100..1402d2cc; linker
assertions prevent overlap and extension beyond 14030000. No additional SRAM
state is allocated. This variant includes inlined/private helper code rather
than relying on coincidentally named helpers in other object files.

Every preexisting binary section is unchanged. Two complete builds reproduce
all section bytes with no undefined symbols. The ARM harness now executes
both isolated and full-linked transmit code, each across all fifty success,
ownership, timeout, SETUP and partial-write scenarios. Compiler stack reports
remain 96 bytes for entry plus eight for validation. These 100 cases plus the
native fault test pass: **101 tests**. State and callbacks are fixtures; this
does not establish producer-to-task ownership or actual controller behavior.

Reinspection of pinned stock task instructions identifies **10012df8**, the
BL to IN helper 100127d2, as a candidate metadata-specific interception site.
Unclaimed traffic must preserve that exact helper behavior. A custom path
cannot simply return the internal TX enum: 10012e04 subsequently examines
the stored vendor result at original SP+10, while 100127d2 normally advances
the buffer pointer and subtracts the accepted byte count. The wrapper must
separately establish byte accounting, distinguish observation WAIT from
completion, route failures into cancellation without stale stock actions,
and prevent a second stock PRIME. The stock task tail at 10012f64 clears a
task flag and loops; bypassing to it is not yet proved a sufficient lifecycle
transition. Evidence: `metadata-task-vendor-prime-raw.txt`,
`metadata-in-prime-raw.txt`, `reader-ep0-task-tail-raw.txt`.

Next steps remain fixed bounded hardware callbacks and the matched-task
entry/return contract, followed by full stack/ownership/installation audits.
No call-site patch, live USB request, flash write or SD write was made. Phase 6
and the external-flash installation/recovery gates remain open.

## Full transmit-start ARM ABI exercised (2026-08-31)

`tests/metadata_transmit_arm_probe.c` compiles the complete orchestration into
an isolated **1,184-byte** ARM object at synthetic SPIFI address 1402d400.
The full-candidate linker does not yet include it. Two builds reproduce all
binary bytes and stack reports with no undefined symbols. Compiler frame
sizes are 96 bytes for the transmit entry, zero for capture matching and eight
for submission validation: **104 bytes known subtree stack**, excluding real
callbacks, caller alignment/frame and exception nesting. Descriptor staging
and inlined observer operations are already included in that 96-byte frame.

Fifty ARM emulation cases exercise both saved PRIMASK values and 25 scenarios:
successful active/busy/completion observation, failed prime, preexisting busy
state, invalid descriptor base, timeout, stale capture, absent ownership,
failure at each of eleven writes and SETUP at each of five checks. The harness
supplies the real six stack arguments, verifies eight-byte callback alignment,
fixed callback context, exact write sequence/values, barriers, finite operation
counts, SP/mask restoration and state/stack write boundaries. Partially
published submissions retain their PREPARED/ARMED identity. Hardware callbacks
are modeled and do not establish real DMA ownership or controller behavior.

Together with native transmit/observer/publication tests and descriptor/stock
boundary regressions, **121 tests pass**. Next work is full-candidate linking,
fixed bounded hardware callbacks, stock-task ABI/return-path integration
(preventing a second stock PRIME), and measured complete task-stack accounting.
External-flash installation/recovery gates remain separate. No TT request,
flash operation or SD write occurred; Phase 6 remains open.

## Bounded metadata transmit-start orchestration implemented (2026-08-31)

`firmware/tt-metadata-transmit.h` now connects publication consumption,
submission reservation, private descriptor preparation, dTD/QH writes, PRIME
and the post-prime observer through trusted bounded callbacks. This is an
offline component, not an installed stock-callback replacement. Its entry
contract explicitly requires exclusive descriptor/QH/buffer ownership and
prior quiescence/retirement proof under the common guard. Sampled register
zeros and the caller's ownership argument are not themselves that proof.

The routine checks pending SETUP, consumes the response identity once, rejects
busy PRIME/STATUS/FLUSH/COMPLETE, validates the pinned descriptor/QH bases,
reserves an IN token and stages the fixed descriptor privately. After another
generation/SETUP check, it copies eight dTD words and updates two QH words.
A barrier, deadline/generation/SETUP check and submission arm precede observer
initialization. PRIME writes only bit 16, once, then a barrier and the observer
run immediately. There is no stock polling call or hardware wait loop.

The bounded success path has at most fifteen reads, eleven writes, four clock
calls and two barriers; callback execution costs remain external. A write
callback returning failure may already have changed hardware. Accordingly,
every failure after reservation retains the exact token in PREPARED or ARMED
state for explicit cancellation. No path releases descriptors, clears events,
automatically retries PRIME or republishes the same response generation.
Return values are an internal TX enum, **not stock callback success values**.

The native UBSan/trap test checks seven normal/busy/timeout/completion modes,
failure at each of eleven writes (including a write that happened despite a
failure return), SETUP at each of five checks, exact descriptor/link/prime
values, barriers and attempted replay. Together with descriptor, observer,
publication and stock-boundary tests, **71 tests pass**. This does not exercise
real controller interlocks, callback costs, initialization or IRQ nesting.

Next work must ARM-compile/link the orchestration, bind fixed bounded hardware
callbacks, prove its entry ownership contract and stack budget, and connect
its results to the existing task/completion/cancellation path without allowing
stock to prime a second time. External-flash installation gates also remain.
No live USB request, flash operation or SD write occurred; Phase 6 is open.

## Observer external-flash layout linked and emulated (2026-08-31)

New offline build option `--with-spifi-metadata-observer` extends the descriptor
candidate. It places observer begin/step and their validator together at
**1402d100..1402d2cc** (460 bytes) and its zero-initialized writable record at
**10017fd0..10017fe8** (24 bytes). Local SRAM has 24 bytes left after that
record. This code placement is mutually exclusive with the earlier SPIFI-flush
variant that starts at the same address; linker assertions reject combining
them. It does not move the existing flush code out of SRAM.

All preexisting binary sections remain byte-identical. Two complete builds
reproduce every binary and have no undefined symbols. The initial link failed
with ELF segment file-offset errors when the high-address code section preceded
lower SRAM code; placing it after the SRAM sections corrected the segment
layout without changing the intended runtime addresses.

The ARM observer harness now runs both isolated and full-build SPIFI variants.
The latter executes code at its linked 1402d100 address, initializes/updates
the actual linked SRAM record, and invokes modeled read/clock callbacks in
another code region. The same 22 ABI, ownership, SETUP, deadline, completion
and budget cases pass for each variant. Together with the native observer
test, **45 tests pass**. Stack frames remain 32 bytes plus the validator's
eight, excluding real callbacks and exceptions.

This proves candidate linking and ARM execution in emulated memory, not real
SPIFI fetch timing, flash capacity, write/install safety, initialization by
the boot loader or runtime SRAM ownership. No installer or live transmit call
was added. The next integration still needs the bounded descriptor-publication
and prime operation, cross-bank entry, observer scheduling and lifecycle
completion/cancellation. External-flash installation/recovery gates remain
mandatory. No USB requests, flash writes or SD writes occurred; Phase 6 is open.

## Post-prime observer ARM ABI and footprint verified (2026-08-31)

`tests/metadata_prime_observer_arm_probe.c` exposes the begin/step operations
for an isolated Cortex-M3 build. Two builds reproduce all binary bytes,
symbols and stack-usage reports, with no unresolved symbols. Total code is
**460 bytes**, including the shared submission validator. Begin and step each
save 32 bytes; the validator adds eight, for a **40-byte known call-chain
subtotal**, excluding actual read/clock callback frames and exceptions.
Observer state is six words (**24 bytes**); no state allocation or full-build
placement has been made. The synthetic linker address is not an SRAM claim.

Twenty-two ARM emulation cases execute real initialization, including the
by-value two-word token and three stack arguments, then real step code with
the fifth context argument on the stack. Read/clock callbacks are spies;
they verify eight-byte callback SP alignment, context and exact register-read
order. Cases cover both saved interrupt masks and active/busy/completion,
SETUP at either read, prime failure, deadline before/during observation,
epoch/serial mismatch and exhausted step budget. Tests check restored SP/mask,
state/stack write bounds and unchanged submission ownership. The combined
ARM/native observer, publication and stock-boundary run passes **45 tests**.

This measured 460-byte component does not fit the current leftover SRAM gaps
as a contiguous addition. A complete implementation needs code relocation,
reuse of existing helpers, or the separately gated external-flash placement;
it cannot simply be appended after the descriptor builder. Full runtime
consumer wiring, callback costs, 24-byte state lifetime, descriptor/prime
ownership and live validation remain unresolved. Nothing was sent to the TT
or written to firmware/SD storage; Phase 6 remains open.

## Documented post-prime protocol and bounded observer (2026-08-31)

The local NXP UM10430 Rev. 3.1, section **23.10.8.2**, page 606
(`evidence/reference/nxp/UM10430.txt`, lines 33083–33100), requires an immediate
post-prime ENDPTSETUPSTAT check. PRIME clearing with STATUS set indicates a
primed transfer; PRIME clearing without STATUS indicates failure. A later
SETUP automatically clears endpoint status. Thus CPU interrupt masking alone
is not the controller interlock, and a pre-prime check alone is insufficient.
The preceding section also requires flushing/deallocating previous control
transfers before linking a new transfer. This is manufacturer evidence, not
a newly observed property of this particular live device.

`firmware/tt-metadata-prime-observer.h` implements the post-prime observation
part without MMIO writes or polling loops. Each step validates the saved
submission serial/epoch against the existing ARMED IN owner, checks a wrapping
deadline and decrements a finite step budget. Its first controller read is
SETUP, followed by PRIME, STATUS, COMPLETE and SETUP again, at most five reads
and two clock calls. A pending SETUP or changed epoch requests cancellation;
busy PRIME can await another bounded task turn; idle-without-status fails.
A completion bit produces a separate completion-attribution result, not a
claim that this particular transfer completed. ACTIVE is likewise a historical
observation, not a permanent hardware guarantee. Terminal results are sticky.

No outcome frees the descriptor, releases the submission, retries PRIME or
acknowledges completion. Hardware transitions after the final read remain the
responsibility of the existing lifecycle hooks. Callback boundedness, prompt
scheduling immediately after PRIME, coherent hardware ownership and actual
runtime wiring remain caller obligations. The observer is not yet ARM-linked
and has no measured code/stack allocation in the full candidate.

The native UBSan/trap test covers all 32 combinations of observed endpoint
bits with and without unrelated-bit noise, exact read order, at most five
reads, duplicate initialization, sticky results, time/step exhaustion,
clock wraparound, serial/phase/epoch mismatch, missing I/O and a busy-to-active
transition. Valid submission state remains unchanged throughout. Together
with publication-policy and executed-stock-boundary regressions, **23 tests
pass**. Next integration must connect token consumption/reservation, descriptor
publication and the PRIME write to this observer and completion/cancellation,
then account for the complete ARM layout and stack. No live requests, flashes
or SD writes occurred; Phase 6 remains open.

## Descriptor builder linked in near SRAM; staging cost measured (2026-08-31)

New offline option `--with-ram-metadata-descriptor` extends the publication
candidate with `.metadata_descriptor` at **10017f90..10017fd0**, 64 bytes,
leaving 48 bytes to the local SRAM boundary. Linker assertions protect against
commit-helper overlap and require the publication layout. Every earlier binary
section remains byte-identical, and two complete builds reproduce every binary.
This places the builder but does not wire a transmit consumer to call it.

`test_metadata_descriptor_combined.py` executes the fully linked function
using a caller-owned stack staging fixture and checks output/canary boundaries.
Compiler stack usage is **16 bytes** for register saves, not zero; the first
test incorrectly expected zero and failed, prompting correction. A private
32-byte staging frame therefore costs **48 or 52 bytes** including these saves
and 0/4 bytes of caller alignment. This is a local subtotal, not proof of total
task stack availability with caller frames, nesting or exceptions. No permanent
staging allocation was added. A real consumer must copy the staged image into
separately owned DMA storage before the staging frame goes out of scope; it
must never publish a pointer to this short-lived stack image.

The combined-layout and descriptor suite passed **48 tests**. A final rerun
of the combined test also passed after adding an explicit assertion that
register-save writes total exactly sixteen bytes below the staging frame.

Controller ownership, SETUP interlock, bounded prime, cancellation/completion
and full consumer stack accounting remain open Phase 6 gates. No live request,
firmware flash or SD write occurred.

## Bounded private metadata descriptor preparation implemented (2026-08-31)

`firmware/tt-metadata-descriptor.h` now prepares the fixed twenty-byte response
dTD image in private eight-word storage, without polling, MMIO or QH access.
It rejects null/unaligned destinations and capacities below eight words before
writing; accepted calls write exactly 32 bytes. The response buffer and size
are fixed, not caller-selected. This is preparation only: callers must not
pass a live/controller-owned descriptor, and the active token in the private
image is not permission to publish it.

Sixteen seeded differential cases execute the pinned stock descriptor builder
with the same fixed response and compare its dTD bytes to this implementation.
Thirty native bounds/alignment cases verify rejection and untouched canaries;
native code uses UBSan/trap. An additional ARM test builds twice identically
with no undefined symbols, then executes sixteen accepted/rejected input pairs
with a 100-instruction budget and checks output, return value and restored SP.
The isolated Cortex-M3 build is **64 bytes**, within the 112-byte local tail
gap, but has not been linked into the full candidate. That measurement does
not include call veneers or allocation of the private 32-byte staging buffer.

Together with stock descriptor-boundary and publication-policy regressions,
**69 tests pass**. Only memset is modeled in the stock differential test;
controller/DMA behavior remains outside its scope. The next integration must
provide proved private staging storage and a bounded publication operation
that checks ownership/SETUP, links the descriptor, issues prime and handles
completion/cancellation without reusing a consumed generation. This addition
does not close those gates. No USB traffic, flashing or SD writes occurred.

## Actual stock descriptor/prime boundary executed offline (2026-08-31)

`tests/test_metadata_stock_descriptor_boundary.py` executes pinned image-0
instructions for the IN wrapper 10011fd8, descriptor builder 10011a74 and
endpoint index helper 100118e4. Unlike the earlier task-chain tests, transmit
is not a spy here. Only the 32-byte memset is modeled. Controller registers
and hardware acknowledgement remain explicit fixtures, not USB/DMA emulation.

Twenty cases cover both saved interrupt masks, both stock SP alignments, idle
completion, descriptor busy, prime busy, the wrapper's type-one shortcut and
a SETUP arriving immediately after the builder's idle check. They establish:

- A persistently active EP0 IN status repeats the loop at 10011aa6 without
  descriptor writes or prime. A persistently asserted prime bit repeats the
  separate loop at 10012014 after descriptor publication. Both exceed the
  1,500-instruction test budget; the raw loops contain no software deadline.
- With fixture bases D000/C800, EP0 IN uses dTD 2000d020 and QH 2000c840.
  The builder produces next=1, token=00148080, buffer=10005a2e, four following
  page fields=10006000 and trailing zero. It links QH+8 and clears token bits
  six/seven in QH+0c. Tests check exact resulting words and write boundaries.
- The stock prime write at 10012004 is a read/OR/write. An unrelated fixture
  prime bit 2 is included in the resulting 00010004 write. This observation
  is not a claim about hardware side effects of rewriting that bit.
- Neither routine reads ENDPTSETUPSTAT. A pending SETUP injected after the
  idle check still permits descriptor writes, prime and return=20, including
  with PRIMASK=1. Masking CPU interrupts does not freeze hardware events.
- The endpoint type-one fixture skips the post-prime loop but does not remove
  the descriptor-side wait. Changing this flag is not a boundedness fix.

Therefore the consumer must **not** simply take its publication token and
call stock transmit while holding the guard. The next implementation needs a
metadata-specific bounded descriptor/prime operation, preserving unrelated
stock traffic, rejecting busy ownership instead of polling, and validating
the SETUP/controller interlock at the hardware publication boundary. A check
only at 10012004 is too late to prevent earlier descriptor modification.
CPU serialization, hardware SETUP races, completion/cancellation ownership and
initialization remain distinct obligations. These tests characterize the
unsafe stock path; they do not install or prove the replacement. The combined
stock-boundary, post-vendor-prime, publication-policy and late-SETUP regression
run passed **93 tests**. No device
traffic or storage writes occurred, and Phase 6 remains incomplete.

## Producer publication fits across existing SRAM banks (2026-08-31)

The opt-in offline build `--with-ram-metadata-publication` now integrates
generation capture and publication commit into the masked snapshot guard.
It revokes the old armed flag before production, captures the original epoch,
and commits only after validating the snapshot result and current SETUP state.
The consumer policy is **not yet connected to transmit**.

This extends the existing multi-bank layout without external flash or further
shrinking the snapshot implementation:

| Section | Address interval (end exclusive) | Bytes |
| --- | --- | ---: |
| New commit helper | 10017f24..10017f90 | 108 |
| Expanded guard | 2000d6b8..2000d7b8 | 256 |
| Relocated result wrapper | 10089fc4..10089ffa | 54 |
| Expanded lower entry | 20003f98..20003fe4 | 76 |
| New publication record | 20003ff8..20004000 | 8 |

The result wrapper moves out of the guard's bank into second local SRAM.
Cross-bank veneers are included in these measured sizes. The resulting local
tail gaps are 112 bytes after the commit helper, six after the result wrapper,
twenty before the publication record, and 72 after the guard before D800.
These are candidate linker-layout gaps, not proof of stock runtime ownership.

`tests/test_metadata_publication_arm.py` builds the complete candidate twice
and verifies identical section bytes. Against the previous hook candidate,
only guard/result/lower binaries change, plus the two new helper/state binaries.
Twenty-four ARM emulation cases exercise the actual stock task/callback/hook
chain with two SP alignments, both saved interrupt masks, valid publication,
duplicate/stale identities, and pending SETUP before/during/after production.
Record writes occur under the mask, original generation reaches commit, and
SP/mask restore correctly. With the two native policy tests, **26 tests pass**.
The transmit and stall functions remain spies, not hardware emulation.

The pending-after case deliberately still reaches transmit: producer-side
publication does not close the late-SETUP race. Next work must consume the
record at the descriptor/prime boundary with proved ownership and bounded
exclusion; no live activation is justified yet. No USB requests, resets,
recording, firmware flashes or SD writes occurred. Phase 6 remains open.

## One-use metadata publication policy defined and tested (2026-08-31)

`firmware/tt-metadata-publication.h` defines an **eight-byte** record containing
the last published generation and a separate armed flag. Retaining the generation
after consumption prevents rearming the same SETUP identity; using a separate
flag avoids sacrificing a bit of the existing 32-bit generation space.

Producer contract: revoke the armed flag before modifying the response; capture
the original generation before production; commit only a successful snapshot
whose original generation still equals the current epoch and whose capture
matches exact metadata SETUP words with no pending SETUP. A failed or duplicate
commit revokes prior authority without erasing generation history. The commit
must not substitute a newly observed generation for the original one.

Consumer contract: call only for a metadata-owned prime attempt, under common
exclusion; atomically consume the armed flag and require the original generation,
current capture, no pending SETUP, pinned context/IN buffer, endpoint 80 and
twenty-byte length. A failed attempt is consumed too. A repeated attempt or
republication of the same generation fails; a valid newer generation can publish.
The generation high-water mark must not be reset to retry or across an unproved
hardware lifetime transition. Barriers, descriptor ownership and exclusion
through the bounded hardware operation remain caller responsibilities.

Two native UBSan/trap cases test both supported boot-generation policies, all
generations 0..255, every bit of both SETUP words, zero/exhausted/stale states,
pending status, invalid context/endpoint/buffer/length, invalid armed flags,
snapshot errors, replay, revocation, newer replacement and terminal exhaustion.
Together with the unchanged 30 late-SETUP characterization cases, **32 tests
pass**. The latter still reproduce the uncorrected live-activation gate.

This is a software policy, not an installed record or priming implementation.
No ARM layout/frame or physical allocation claim is made for its code yet.
Next integration must capture/publish from the snapshot path and consume at
the audited descriptor/prime boundary without introducing unbounded masked
polling. No device traffic or storage write occurred; Phase 6 remains open.

## Late-SETUP counterexample: callback guard does not cover prime (2026-08-31)

`test_metadata_late_setup.py` now runs the complete pinned task fragment from
10012dd6 through its real vendor callback, actual hook-enabled metadata chain,
stock callback returns and stock IN helper, stopping at task completion
10012f64. There are no PC redirects into custom code. Capture/controller
status and asynchronous events remain fixtures; transmit 10011fd8 and stall
10011e94 are modeled spies.

Thirty passing characterization cases cover two stock SP alignments, pending
status / epoch change / both, and five injection choices: none, before callback
admission, stock lower epilogue 1000b9a8, vendor return 10012ff2, and task point
10012df6 immediately before its IN-prime helper call. Epoch changes are only
injected at verified unmasked points. Early invalidation stalls without
publishing a snapshot. With no event, the fixed twenty-byte snapshot is sent.
**Every tested late injection still reaches transmit**, even with pending
SETUP status and/or a generation mismatch visible at that call.

This is an explicit counterexample to claiming that the callback's IRQ guard
protects the entire snapshot-to-prime software interval. It is NOT proof that
the physical controller would actually transmit stale data: descriptor/USB
hardware behavior and any controller interlocks are outside this harness.
Passing this test means the open gate was reproduced, not closed. A future
fix must revise these late-event expectations to reject/defer appropriately.

The hook candidate remains unfit for live activation on this evidence. The
next correction must bind the accepted snapshot to its original SETUP identity
and revalidate at the actual descriptor/prime boundary, while preserving stock
traffic and proving bounded cancellation/descriptor ownership. Merely checking
again before returning from the callback leaves another interval before prime;
holding a mask around unbounded stock polling is not established safe either.
No firmware behavior was changed this turn, and no USB request or storage write
occurred. Offline work can continue without a user reset.

## Full lower-entry integration and real opt-in hook execution (2026-08-31)

Two new offline build options are available:

- `--with-ram-metadata-lower` adds the 66-byte lower entry at
  20003f98..20003fda without changing any older binary.
- `--with-ram-metadata-hook` additionally compiles the host assembly with
  `TT_METADATA_DISPATCH`. The existing reader handler still runs first.
  Only its unclaimed result reaches a new branch into the metadata lower
  entry; metadata unclaimed traffic reaches the exported legacy entry.

The hook variant grows near code from **3066 to 3078 bytes**, leaving 222
bytes in that bank. Legacy entry moves from 10017342 to **10017346**, resolved
by symbol rather than an independent hard-coded target. The lower entry
remains byte-identical to its isolated build; aligned AHB headroom is 36 bytes.

The exact changed-section set is seven binaries: near code, reader code,
AHB code, the reset/setup/setup-copy hook branches and metadata claim branch.
All other binary sections, including all state, are unchanged. Disassembly
shows the two reader call targets moving with the near policy-revoke thunk
by twelve bytes, three hook destinations moving by twelve, one AHB long-call
thunk's submit-and-kick target moving by twelve, and the claim branch tracking
the four-byte legacy-entry move. Tests pin every differing byte outside near
code and decode the hook/reader branch target shifts. Two complete hook
builds reproduce every binary with no unresolved globals or relocations.

`test_metadata_lower_entry.py` now runs three variants: isolated entry,
combined lower entry, and hook-enabled full build. **All 84 cases pass**.
In the hook-enabled cases the pinned stock handler executes the actual linked
hook bytes at 1000b97c, the real near wrapper and reader-first path, the new
metadata branch/entry, and stock epilogues. There is no PC redirect at the
lower hook in this variant. Original stock-created frames, fixed arguments,
SP/mask restoration, bounded writes and rejection/unowned behavior are checked.
One layout/delta audit and both previous vendor-hook regressions also pass:
**87 targeted tests total**.

This is still emulated offline code, not installed firmware. Capture and
controller status are fixtures; unowned traffic stops at legacy entry instead
of invoking legacy DSP backends. The 20-byte output budget is not a proof of
exclusive physical buffer ownership. New-SETUP exclusion through later stock
prime, RAM ownership/loading, task-stack/timing and live boot/audio/recovery
gates remain. No physical USB request, flash or SD write occurred.

## Lower-entry argument adapter executes after the real stock prologue (2026-08-31)

`tests/flash_metadata_lower_entry.S` reconstructs the custom eight-argument
call from the recovered lower-handler context: original SETUP words at SP
and SP+4, phase r5, actual r7, buffer r8, and pinned normal context 100059c4.
It reserves/aligns outgoing stack arguments, calls the result wrapper, restores
its frame and branches into the tested claimed-result continuation. It is a
lower-hook continuation, not a normal BL-callable function. Its fixed 20-byte
output budget bounds this snapshot; it is NOT proof of scratch allocation or
DMA ownership. Received zero is useful only on the independently admitted
phase-one IN path; other phases/directions still reject.

Two isolated builds reproduce **66 bytes at 20003f98..20003fda**, including
the cross-bank branch thunk and context literal. The next four-aligned
address is 20003fdc, leaving 36 candidate AHB bytes. The adapter's own frame
is 24 or 28 bytes. The tested stock-adapter/lower-handler/custom chain writes
within **192/196 bytes below the stock vendor-adapter entry SP**, excluding
the parent task frame and exceptions. This remains a measured call-chain
bound, not whole-task stack safety.

`test_metadata_lower_entry.py` executes the pinned stock vendor adapter at
10012f70, its actual BLX into stock handler 1000b8fc, the real handler prologue,
the new entry, full-candidate result/guard/snapshot/branch, and real stock
epilogues. **28 cases pass**: two SP alignments, both PRIMASK values, and
valid/stale/pending/wrong-length/OUT/phase-two/unowned inputs. Tests check
arguments at the real result entry, original SETUP storage, bounded writes,
callee-saved register restoration, exact returned SP/mask, unchanged output
on rejection and unowned arrival at the legacy entry with its context intact.
No separately fabricated lower frame is required in this new test.

The hook interception at 1000b97c is still a harness PC redirect; it is not a
patched branch. Capture state and pending MMIO are fixtures, and the test stops
before executing legacy backends on unowned traffic. `metadata-lower-prologue-raw.txt`
records the fresh read-only disassembly; export pins compare it to stock image
bytes. The new entry is not yet linked into the full image or installed.
Buffer lifetime and the later stock-prime interval remain gates. No physical
device request or storage write occurred; Phase 6 remains incomplete.

## Claimed-result branch linked to the real legacy symbol (2026-08-31)

`--with-ram-metadata-branch` includes the twenty-byte continuation at
10089fb0..10089fc4 in the full result-wrapper candidate. The host assembly
exports `tt_metadata_legacy_custom` as a Thumb alias of its existing
`legacy_custom_request` label. It adds no instruction and enables no new
route. The full linker resolves the branch against that actual symbol,
not a separately maintained numeric fallback address. Stock epilogue remains
the pinned 1000b9a8 continuation. Assertions require the result wrapper,
prevent overlap with the alignment entry and enforce the second-local bank end.

The branch's full-linked bytes equal the isolated bytes. Execution fixtures
now load the full-linked branch; its fallback target bytes are checked from
the same fresh build. The explicit stock-epilogue register/frame checks and
stock rejection-without-transmit checks remain active. The full layout still
has 60 second-local bytes after the branch and 68 USB-bank bytes after the
result wrapper; first-AHB headroom is unchanged at 104 bytes.

The branch/full-chain/preservation run passes **242 tests**; the existing
vendor-hook regression passes another **two**. Two complete branch builds
reproduce every binary, add exactly `metadata-branch.bin`, and preserve every
prior binary. ELF symbol checks confirm the actual fallback alias, with no
unresolved global symbols or relocations. The old vendor-hook instruction
and size pins still pass after exporting the alias.

This links a destination for normalized metadata results but does not yet
make the existing lower hook call metadata. The fixture still supplies the
restored lower-handler context. Connecting the upstream ABI, proving buffer
capacity/ownership and closing the snapshot-to-prime lifetime interval remain
necessary before live activation. No device request or storage write occurred.

## Real claimed-result branch reaches stock epilogue or legacy entry (2026-08-31)

`tests/flash_metadata_claim_branch.S` replaces the harness's claimed decision
with a **20-byte assembly continuation at 10089fb0..10089fc4**. It consumes
the result wrapper's r1/r0 pair in the restored lower-handler context. Zero
claimed branches to existing legacy entry **10017342**; nonzero claimed
normalizes stock success into r5 (only r0==1 succeeds) and branches directly
to stock epilogue **1000b9a8**. It allocates no frame and is NOT a BL-callable
C function: the original lower-handler frame must already be restored.

The branch is isolated, not yet in the full ELF. Two builds reproduce exactly;
the fallback target's first ten bytes are checked against a fresh complete
result-wrapper candidate, not an address copied unchecked from an old log.
The pinned stock epilogue is executed rather than replaced by a return stub.
This placement would leave 60 bytes in the second-local candidate gap.

All **241 targeted tests pass**. The 240 guarded-chain execution cases now use
this real branch for normalized results. Claimed paths execute the stock
epilogue, restore its saved registers and consume its exact 32-byte frame;
unclaimed paths stop at the actual legacy entry without changing SP or the
tested live arguments. The original saved frame is unchanged. Claimed results
then continue into the pinned stock post-vendor/prime path: success transmits
20 bytes, rejection stalls without transmit. One build/target test is additional.

The upstream restoration/frame and transition into the stock task are still
fixtures; legacy dispatch is stopped at its entry, not run through its DSP
backends. The metadata namespace's six/eight-argument adaptation and buffer
capacity/ownership remain unconnected, as does new-SETUP exclusion through
prime. No stock hook or physical firmware changed and no USB request occurred.
Phase 6 remains incomplete.

## Result wrapper included in full SRAM candidate (2026-08-31)

`--with-ram-metadata-result` adds `metadata-result.bin` to the complete guarded
metadata candidate. It remains **44 bytes at 2000d790..2000d7bc**, exactly
matching isolated bytes, and leaves **68 bytes** before 2000d800. The linker
requires the guard, rejects overlap with it and enforces the gap ceiling.
The wrapper's 24-byte compiler frame and the 112-byte tested custom-chain
subtotal are unchanged; neither is a whole-task/exception stack bound.

The result fixture now executes isolated and full-linked wrappers alongside
the direct-guard cases, using both guard and downstream placements: 240
execution cases. Claimed cases continue through pinned stock post-vendor
instructions with transmit/stall spies; success publishes twenty bytes and
rejection never invokes transmit. The claimed/unclaimed branch itself remains
a harness action, not recovered/installed assembly dispatch.

All **246 targeted tests pass**: 240 execution cases and six full-layout
preservation cases. The result variant rebuilds identically, adds exactly one
binary and preserves every older binary byte-for-byte. Its ELF has no
unresolved globals or relocations. Shell syntax validation also passes.

No firmware callback or host command was enabled. The remaining production
work is stock argument/provenance adaptation, explicit claimed branching,
buffer ownership and current-SETUP validation through prime, then the existing
loader/install/live gates. No device traffic or storage writes occurred.

## Metadata result normalization exercised through stock prime path (2026-08-31)

`tests/flash_metadata_result_probe.c` wraps the real eight-argument guard.
It returns a uint64_t custom AAPCS result: **r1 is claimed, r0 is stock
success**. Unowned is (0,0), admitted success is (1,1), and any other guard
result is claimed failure (1,0), with pairs written here as (r1,r0).
The future dispatcher must test r1 before returning r0 or taking legacy
fallback. This is explicitly NOT a direct stock-callback replacement.

The wrapper never clears through the supplied actual pointer on rejection:
that pointer may itself have caused scalar rejection. It returns zero as
stock result; the tested stock failure path clears its own trusted actual
field after calling stall. Output/length remain unchanged until that stock
path runs. This avoids turning result translation into an invalid-pointer
write while preventing the nonzero-rejection-before-prime hazard.

Two isolated builds reproduce **44 bytes at 2000d790..2000d7bc**, leaving
68 bytes before the candidate gap end. Compiler frame is **24 bytes**;
with the guarded chain's 88, the tested custom chain uses at most **112
bytes below this wrapper's eight-aligned entry SP**, excluding upstream
callback frames, caller arguments and exceptions. The wrapper is not yet
part of the combined ELF.

The guard suite now runs with and without result normalization, across both
guard/downstream placements, for **160 passing cases**. It executes the actual
wrapper, guard, alignment entry, admission adapter and snapshot. It checks
the claimed/success register pair, mask/stack restoration and unchanged output
on rejection. For claimed results it then executes pinned stock instructions
at 10012dde and the stock IN helper with the actual returned r0. Accepted
requests call transmit with exactly the fixed output and 20 bytes; every
claimed rejection calls stall without calling transmit. Unowned requests are
not fed to this stock completion path by the harness.

The branch on claimed and the transfer between custom return and stock task
are modeled by the harness; transmit/stall are spies. This does not establish
an installed dispatch branch, six-to-eight argument conversion, buffer/DMA
ownership or exclusion of a new SETUP before prime. These remain production
integration gates. No USB request, device write or installation occurred.

## Stock primes nonzero vendor results before checking exact success (2026-08-31)

Fresh read-only Ghidra exports recover the complete IN helper and the task's
post-vendor path: `metadata-in-prime-raw.txt`,
`metadata-task-vendor-prime-raw.txt`, and `metadata-usb-constructor-raw.txt`.
Their exported bytes are checked against hash-pinned image 0, not trusted
solely because the disassembler printed them.

The task at **10012dde** checks whether the vendor result is nonzero. For
nonzero results it may call **100127d2** (IN data) or **100127c8** (zero-length
status) before reaching the exact-one success check at **10012e06**. Thus
passing router rejection `ffffffff` or another nonzero value through to stock
can start a transmission and only then stall. This strengthens the requirement
already encoded in `tt-reader-vendor-result.h`: claimed rejection must become
stock result **zero**, and our dispatch must exit rather than fall through.
That helper is still not connected to the metadata callback path.

The data helper loads actual from context+124, clamps each submission to 64,
loads the published pointer at context+120 and calls 10011fd8. It then advances
the pointer and subtracts the helper's return from remaining actual. It does
not reread wLength or validate a SETUP generation. A 65-byte actual paired
with requested length 20 still submits 64 in the fixture; this is evidence
that the stock helper is NOT an output-capacity or request-length guard.
The constructor zeroes 0x154 context bytes; that fact and these fixed offsets
alone do not establish exclusive lifetime of the IN scratch region.

`test_stock_metadata_prime.py` executes the actual post-vendor task instructions
and actual IN helper, with transmit/stall routines as spies. **40 cases**
cover five return values, zero/nonzero requested length and actual lengths
0/20/64/65; one further test pins all three new exports. All **41 pass**.
Result zero never calls transmit; one transmits without stall; 2, 7fffffff
and ffffffff transmit before stalling. Pointer/count behavior is checked with
the explicitly modeled accepted-byte return. These tests do not execute USB
descriptor hardware or prove physical transmission/cancellation success.

Production integration consequently needs both claimed-result conversion and
ownership revalidation through the later prime boundary. Merely restoring
PRIMASK after our snapshot does not cover the interval until stock primes.
This investigation made no firmware/control-flow patch and sent no USB request.
Phase 6 remains incomplete; buffer lifetime/prime integration remains next.

## Full SRAM candidate includes the captured-SETUP guard (2026-08-31)

`--with-ram-metadata-guard` extends the aligned-entry candidate with
`metadata-guard.bin`, **214 bytes at 2000d6b8..2000d78e**. The next aligned
address remains 2000d790, leaving **112 USB-bank bytes** before 2000d800.
Its executable instructions/literals equal the isolated guard; only the
isolated section's two trailing `d4 d4` linker-fill bytes are absent.

The full linker aliases `tt_metadata_epoch` at the existing `.setup_epoch`
and `tt_metadata_capture` at the existing `.setup_capture`, rather than
creating independent state or hard-coding separate allocations. Symbol checks
pin epoch 200023e8 and both capture symbols at 200023ec. The guard uses the
same boot-epoch-one compilation as the event-pump path. Assertions require
the aligned entry, prevent overlap with flush state and enforce the gap end.

The guard execution fixture now tests both isolated and full-linked guard
bytes against both isolated and combined downstream adapter chains: 80 cases
cover valid and denied capture states with both incoming interrupt masks.
The full-linked bytes are executed, with only the specifically checked
trailing-padding difference admitted. This remains software execution with
fixture capture and pending-register contents, not real IRQ/DMA timing.

All **85 targeted tests pass**: 80 execution cases and five full-build
preservation cases. Two guard builds reproduce every extracted binary;
exactly the guard binary is new relative to the entry candidate, and every
older binary is byte-identical. The ELF has no unresolved global symbols or
relocations, and the guard's compiler frame remains 40 bytes.

The opt-in guard is not called by installed firmware or a new USB dispatch
entry. Capacity/ownership, stock-ABI adaptation, claimed-result routing,
pre-prime cancellation and complete task-stack/hardware gates remain open.
No device traffic, image installation or physical storage write occurred.

## Captured-SETUP guard executes with the real metadata chain (2026-08-31)

`tests/flash_metadata_guard_probe.c` adds an isolated eight-argument guard
around the real aligned entry, admission adapter and fixed snapshot. Exact
scalar admission happens before any capture/MMIO access. Admitted requests
then save PRIMASK, mask ordinary interrupts, read ENDPTSETUPSTAT once and
validate the existing capture/epoch predicate. The mask remains held through
the downstream snapshot and actual-length publication and is restored on both
success and guarded rejection. Output/actual remain unchanged on rejection.

The code uses the same reserved boot generation one as the current combined
event-pump build. Isolated linker bindings point at epoch 200023e8 and capture
200023ec; the guard does not allocate or mutate duplicate tracking state.
It deliberately still requires caller-provided capacity/received count:
the evidence inspected this turn established stock buffer addresses, not
the complete allocation/ownership contract needed to fabricate those values
in a six-argument stock callback shim.

Two builds reproduce **216 bytes at 2000d6b8..2000d790**, leaving 112 bytes
before 2000d800 in the candidate USB-bank gap. Compiler frame is **40 bytes**.
With the aligned entry's 24 and adapter/snapshot's 24, tested call-chain stack
writes fit **88 bytes below the guard's eight-aligned entry SP**. This excludes
upstream callback frames, original arguments and exceptions.

`test_flash_metadata_guard.py` passes **40 execution cases** against isolated
and freshly built full-candidate downstream binaries. Cases cover both incoming
PRIMASK values and valid, pending, boot-only, zero, exhausted, stale, SETUP-word
mismatch, unowned and invalid-pointer requests. Tests require exactly six
snapshot source reads on success, no output writes on rejection, no pending
register access for scalar rejects/unowned traffic, immutable capture state,
preserved original arguments/canaries and exact SP/PRIMASK restoration.

The guard itself is not yet in the full combined ELF; only its downstream
chain is. Pending-SETUP and capture contents are fixtures. Ordinary interrupt
masking cannot exclude DMA, NMI, or a hardware SETUP arriving after the pending
read; pre-prime cancellation/publication lifetime still needs proof. This is
not a stock-ABI callback, final return-value translator, installed hook or
proof of safe live delivery. No physical device request or storage write
occurred; Phase 6 remains incomplete.

## Aligned eight-argument metadata entry fits full SRAM candidate (2026-08-31)

`tests/flash_metadata_entry.S` supplies a word-aligned-entry/eight-aligned-C
wrapper for the existing eight-argument adapter. It preserves r0..r3, copies
the four original stack arguments into an aligned outgoing area, returns the
tri-state result unchanged, restores r4 and exact incoming SP. It does not
manufacture capacity/received count, establish callback ownership or translate
the six-argument stock ABI.

`--with-ram-metadata-entry` opts into the full RAM adapter candidate plus this
**54-byte entry at 10089f78..10089fae**. The next four-aligned address is
10089fb0, leaving **80 second-local bytes**. The first-AHB snapshot and its
104 bytes of remaining headroom are unchanged. Linker assertions require an
adapter, reject overlap with it and enforce the second-local bank ceiling.

The isolated and combined entry bytes match. The actual adapter/snapshot
execution suite passes **174 cases**: 29 input cases for direct entry, wrapped
eight-aligned entry and wrapped four-mod-eight entry, across isolated and full
combined code. Tests assert C-call alignment, bounded stack/output writes,
exact source reads, untouched response/length on rejection, preserved caller
arguments, r4/r5 preservation and exact return SP. The wrapper consumes 24 or
28 bytes, followed by the adapter's 16 and snapshot's eight: **48/52 bytes
below entry SP**, excluding upstream caller frames, original stack arguments
and exceptions. This is not a whole-task stack bound.

An additional 101 tests pass across four complete-build preservation variants,
native metadata admission and pinned stock-adapter execution. The entry variant
builds twice identically, adds exactly one extracted binary, preserves every
prior binary byte-for-byte and leaves no unresolved globals or relocations.

The new build option is offline only. No installed hook calls this entry;
stock-to-custom argument/provenance adaptation, current-SETUP ownership,
claimed failure translation and physical installation gates remain open.
No USB request, firmware installation or card write occurred.

## Stock callback execution establishes metadata integration prerequisites (2026-08-31)

`tests/test_stock_vendor_adapter_emulation.py` executes pinned image-0 code
10012f70..10012ffe, with only the downstream client and receive-prime routine
replaced by spies. All **96 cases** pass: two stack alignments, both transfer
directions, phases 0/1/2/3/4/14 and client/prime returns 0/1/2/ffffffff.

The executed stock path establishes:

- Only phases 1 and 2 call the client. Registers carry context, both SETUP
  words and buffer; the stack carries actual-pointer and phase.
- Phase 1 uses context+6a and actual context+124, regardless of direction;
  phase 2 uses context+2a and actual context+11c. Stock initializes actual
  to wLength and publishes the buffer pointer before invoking the client.
- Neither buffer capacity nor received count is passed to this client.
  Requested length is not allocation capacity. The new eight-argument
  metadata adapter therefore cannot be directly substituted for the client.
- Stock returns all tested client values unchanged and preserves the client's
  revised actual length. Result normalization/claimed ownership belongs in
  our dispatch shim, not an assumed stock normalization step.
- The adapter uses 24 stack bytes and preserves incoming SP alignment; a
  four-mod-eight SP remains four-mod-eight at the client call. An alignment
  entry is required before calling the new C adapter.
- Phase 4 bypasses the client, calls receive priming and returns one regardless
  of the modeled prime result. Phase 3 returns one without either call;
  phases 0 and 14 return zero without either call. An initial test expectation
  for the non-client branch was corrected against the actual RSBS/ADC result.

Spies, context/table contents and invocation phases are fixture-controlled.
This does not prove task scheduling, DMA ownership, physical buffer lifetime,
prime success, or whole-task stack safety. The earlier result translator is
specific to the client/stock-vendor path: the separate registered-callback
iterator at 10012656 has its own continue/stop rules and must not be conflated
with it. No firmware dispatch was wired or installed and no device traffic
occurred. Next implementation needs an aligned six-to-eight-argument shim,
fixed capacity evidence, current-SETUP ownership and explicit claimed-result
handling; Phase 6 is still incomplete.

## Full offline RAM candidate includes metadata adapter (2026-08-31)

`tools/build_ahb_state_probe.sh --with-ram-metadata-adapter` now extends the
RAM metadata variant with `metadata-adapter.bin` at **10089ef0..10089f76**.
Its 134 bytes include the long-call thunk to the unchanged snapshot at
20003f2c. Compared with the isolated 136-byte section, only two trailing
linker-fill bytes (`d4 d4`) are absent: all instructions and literals match.
The actual combined bytes execute in the emulator, not a substituted isolated
binary. The aligned next allocation is still 10089f78, leaving 136 bytes
on a four-byte boundary; first-AHB headroom remains 104 bytes.

Linker assertions require the RAM metadata variant, prevent completion-code
overlap and bound the adapter below 1008a000. Two full builds reproduce every
extracted binary. Compared with the prior RAM metadata candidate, every older
binary is unchanged, with exactly one new binary section. There are no
unresolved global symbols or remaining relocations. The unchanged compiler
frames are adapter 16 and snapshot eight bytes.

All 62 targeted tests pass: 58 isolated/combined adapter execution cases,
three full-layout preservation cases and the exhaustive native admission test.

Dispatch remains deliberately unconnected. The existing offline vendor-reader
shim in `tests/reader_setup_arm_probe.c` admits only reader commands 30..35;
it demonstrates setup-capture/epoch validation under the interrupt mask and
passes capacity 36 for phase-one IN callbacks. The metadata adapter cannot
simply be called with fabricated capacity/provenance. Next work must integrate
with a validated stock callback path, retain current-setup ownership through
publication, translate rejection without legacy fallthrough, and bound the
whole callback stack. No new installed hook, host USB command, device request
or image/card write was made. Phase 6 remains incomplete.

## SRAM-only metadata adapter fits two existing candidate gaps (2026-08-31)

The isolated `tests/flash_metadata_adapter_probe.c` joins scalar request
admission to the real fixed snapshot. It occupies **136 bytes at
10089ef0..10089f78**, including the cross-bank call machinery, within the
272-byte aligned second-local candidate gap. The unchanged **108-byte**
snapshot runs at **20003f2c..20003f98**, the combined RAM variant's address.
That leaves 136 bytes in this second-local gap and 104 bytes in first AHB.
No external-flash code is needed for this diagnostic composition.

Two isolated builds are byte-identical. `test_flash_metadata_adapter.py`
executes 29 accepted/other/rejected cases with code pages read/execute-only.
Accepted requests read exactly the six fixed cached-RAM fields, write only
the twenty-byte response and then the two-byte actual length (apart from
stack frames). Other/rejected requests do not read data fields or write the
response/actual length. Wrong pointers include unmapped addresses. Every
case returns within the instruction budget, restores SP, preserves stack
arguments and leaves output canaries intact.

The adapter, scalar admission, isolated/combined snapshot, flash-footprint
and tail-extension regression suites pass together: **80 tests**.

Compiler frames are 16 bytes for the adapter and eight for the snapshot;
the emulator bounds this composed call's stack writes to those 24 bytes.
This excludes caller arguments, upstream callback frames and exceptions;
it is not a complete task-stack bound. The adapter uses eight arguments
as an offline interface, not a recovered stock callback ABI.

The adapter has not been added to the combined production layout, stock
hook or USB dispatch. Live ownership/provenance, return-code translation
without rejected-request fallthrough, full linked preservation and delivery
still need resolution. Fitting unused-looking addresses does not prove SRAM
ownership. Cached metadata is not hardware verification or permission to
program U6. No USB request, flash, SD write or installation occurred.

## Snapshot request admission policy, not yet dispatched (2026-08-31)

Added `firmware/tt-flash-metadata-request.h`, a scalar-only candidate admission
policy for request `69`, command `2a` (following existing snapshots `20..29`
and separate from reader commands `30..35`). Exact accepted setup is vendor
device IN (`c0`), index zero, length 20, phase one, received count zero, at
least twenty output bytes, and the existing pinned callback layout: context
`100059c4`, IN scratch `10005a2e`, actual-length field `10005ae8`.
It uses the existing scalar layout predicate before any pointer access.

The policy returns OTHER for another request/command and REJECT for malformed
owned requests, preventing a future adapter from treating an owned malformed
snapshot as updater/other traffic. It dereferences nothing and writes nothing;
actual callback ownership/provenance and safe error propagation still belong
to the future adapter. Matching addresses alone do not establish those facts.

A native UBSan/trap test exhausts all command values, request/type bytes,
16-bit lengths and indices, phase bytes, every single-bit corruption of each
fixed pointer, and capacity/received-count boundaries. The admission test plus
the twenty snapshot execution cases pass (21 pytest cases). No bridge dispatch,
host live command, installation or device request was added. Phase 6 remains
incomplete.

## Metadata acquisition no longer depends on flash relocation (2026-08-31)

Added `--with-ram-flash-metadata`: the complete ordinary completion-retirement
variant plus the fixed snapshot at **20003f2c..20003f98**. Its 108 bytes fit
after the existing flush-entry section, leaving **104 first-AHB bytes**. The
USB-gap flush helper stays in its original SRAM location and no code is placed
in external flash. This removes the circular dependency of modifying U6 before
acquiring its cached identity/capacity.

Both metadata placements remain opt-in. Two baseline/preservation cases
rebuild each variant twice and verify every older extracted binary unchanged.
The RAM-only variant contains no `spifi-flush.bin`. Its metadata bytes equal
the isolated build exactly, and twenty execution cases now cover the isolated
and actual combined RAM addresses, including malformed requests and the exact
fixed read set. All 22 targeted tests pass. The earlier flash-placement option
is retained as an experiment, not required for this snapshot.

This is still the uninstalled combined candidate: removing a U6 dependency
does not close its existing SRAM ownership, loader and lifecycle gates. USB
request admission, output ownership, dispatch and live acquisition are still
missing. No firmware command was enabled or sent; no physical storage changed.
Phase 6 remains incomplete.

## Fixed metadata snapshot appended to opt-in combined build (2026-08-31)

`build_ahb_state_probe.sh --with-flash-metadata` now extends the SPIFI-flush
offline variant with `flash-metadata.bin`, **108 bytes** at
`2000d480..2000d4ec`. That consumes part of the 532-byte vacated code range,
leaving **424 bytes before the existing state at 2000d694**. The separate
328-byte upper gap is unchanged. No code or state was moved beyond the prior
SPIFI-flush relocation.

The snapshot has an explicit output section; its byte-store helper is forced
inline so it cannot silently spill into an unrelated section. Linker guards
reject metadata without the SPIFI relocation and enforce the reclaimed range's
end. An eight-byte compiler frame is recorded, not a whole-path stack bound.

Two complete builds reproduce all extracted binaries. Every pre-existing
SPIFI-flush binary is byte-identical; only the metadata section is added.
Twelve targeted tests pass across combined preservation, snapshot emulation
and the preceding combined flash variant. The existing isolated snapshot
placement also handles the explicit section and remains tested.

No USB command number, dispatch entry, host live request, caller-buffer
admission, installation artifact or physical read was added. This advances
complete-image fit for bounded introspection but does not close the hardware
ownership or delivery gates. No device state changed; Phase 6 remains incomplete.

## Native offline FLS1 decoder (2026-08-31)

`src/flash_metadata.rs` implements the fixed snapshot's Rust decoder, exposed
as `line6-tt decode-flash-metadata <saved-record>`. This command opens only
the supplied local file, reads at most 21 bytes to detect oversize input, and
never constructs a USB client. No live snapshot command has been added.

The decoder requires exactly 20 bytes, the FLS1 marker and zero padding. It
preserves raw ID, cached capacity, software mode byte and backend pointer.
It reports whether capacity agrees with the recovered initializer's exponent
relation and whether the pointer equals the expected backend address, but
always labels the observation cached/non-atomic, hardware-unverified and
not placement-authorized. Unknown mode values and inconsistent cached state
are reported rather than mistaken for malformed transport or a working device.
The captured pointer is never dereferenced. Exponents >=32 do not shift a u32.

Three Rust unit tests cover the shared emulator fixture, every shorter record,
oversize input, marker/padding corruption, all 256 exponent/mode values and
zero initialization. Firmware admission/dispatch and live acquisition remain
unimplemented; there is still no TT metadata observation. No USB request,
firmware installation or device-state change occurred. Phase 6 remains incomplete.

## Fixed cached-flash metadata prototype (2026-08-31)

An isolated snapshot prototype now exists in `tests/flash_metadata_arm_probe.c`.
It emits a twenty-byte `FLS1` record from ordinary fixed RAM only:

| Output offset | Field | Source |
| --- | --- | --- |
| 0 | FLS1 format marker | constant |
| 4 | three cached ID bytes, zero padding | 10007aa0..10007aa3 |
| 8 | cached capacity word | 10007aa4 |
| 12 | zero-extended software mode byte | 10007a60 |
| 16 | cached backend pointer, never followed | 10007a9c |

The caller must supply a trusted private output pointer and exact length 20;
null/wrong lengths return zero before reading any source or writing output.
This is not an arbitrary-pointer admission implementation. No command number
was assigned and neither host nor installed firmware dispatch was changed.
Cached fields are sequential, non-atomic observations, not authenticated chip
identity, current controller mode or proof that initialization succeeded.

Two ARM builds are byte-identical at **108 bytes**, fitting the vacated
532-byte candidate range at `2000d480`; the linker assertion bounds it below
existing state `2000d694`. The initial test write policy exposed the compiler's
eight-byte save frame; the harness now explicitly admits just that frame and
checks restored SP, rather than incorrectly claiming a stackless routine.

Ten emulator cases cover null/non-null and five lengths, including an
unaligned valid output. They assert exactly the six fixed source reads,
bounded output/frame writes, untouched output canaries and return within 500
instructions. A deliberately invalid cached backend pointer is returned as
data, never dereferenced. Fixture ID/capacity are not live TT measurements.
Together with pinned stock-backend regressions, sixteen tests pass.

This remains an isolated probe, not part of either combined variant and not
installed. USB dispatch/admission, host decoding, complete-image fit and the
existing installation/ownership gates must be satisfied before a live snapshot.
No device traffic, firmware source changes or storage writes occurred. Phase 6
remains incomplete.

## Complete chain emulator covers both SRAM and flash variants (2026-08-31)

The existing `test_reader_capture_chain_emulation.py` suite now builds and runs
both `--with-completion-retire-task` and `--with-spifi-flush`. All **156 cases**
pass: the original 78 cases for each layout. The fixture checks the relocated
entry symbol against the fresh ELF, loads the actual combined flash bytes at
`1402d100`, and marks that page read/execute-only. No firmware source changed.

For flash cases, the actual newly linked long-call veneer runs before reaching
the stubbed stock sleep at `100168ac`; SRAM cases retain their former sleep
stub at the shared veneer destination. Only placement-dependent harness
addresses changed. Existing success/failure assertions remain shared, including
real initializer/flush/capture/publication/claim/admitted-retirement paths,
selected-bit acknowledgement after ownership publication, stale-epoch handling,
overflow/wake failure and bounded flush failure cases.

This supports the combined relocation's behavior, not only isolated code fit.
It does not establish SPIFI hardware fetch behavior, mapped-mode availability,
IRQ/DMA races, physical quiescence or production hook admission. The fixture
still owns task/record initialization and models USB registers and RTOS services.
The 532-byte vacated SRAM area remains unallocated. No USB operation, image
installation or device-state change occurred. Phase 6 remains incomplete.

## Combined offline variant reclaims 532 SRAM bytes (2026-08-31)

`build_ahb_state_probe.sh --with-spifi-flush` now builds the complete existing
completion-retirement variant with only the owned-flush code moved to
`1402d100`. It is opt-in and offline: no packager, stock hook or installation
path was changed. Its binary is named `spifi-flush.bin`, not the old
`usb-gap-flush.bin`, to avoid implying the wrong destination.

The combined flash code is **542 bytes**, versus **532 bytes** in USB SRAM;
the extra ten bytes supply a flash-side long-call veneer. This vacates
`2000d480..2000d694`, exactly **532 bytes**, in the candidate layout. The
36-byte state stays at `2000d694..2000d6b8`; the existing 328-byte upper gap
stays separate. No new allocation into the vacated range has been made.

Two complete flash builds are deterministic. Comparing every extracted section
against the previous complete variant shows all other binaries byte-identical,
including state, admissions, completion and retirement code. ELF has no
unresolved globals or relocations. The flash section fits the in-memory-only
secondary extension with unchanged main-bank erase sectors. This last check
is a format experiment on pinned stock, not a package of the combined build.

Initial linking exposed an ELF load-address underflow when moving backward
from AHB addresses to flash in section order. Explicitly giving the moved
section its matching load address resolves it; baseline byte comparisons
verify this did not change the prior extracted sections. Flash ownership,
delivery, mapped-mode availability, full lifecycle integration and rollback
remain open. Seventy related tests pass. No device commands or storage writes
occurred; Phase 6 remains incomplete.

## Flash-linked helper executes with RAM-only mutable state (2026-08-31)

`test_reader_flush_spifi_emulation.py` executes the freshly linked flash helper
at `1402d100`, with that emulated flash page read/execute-only. The actual
alignment wrapper, helper and long-call veneer run; only stock sleep is stubbed.
USB controller registers are modeled memory, not physical-controller behavior.
The attempt and submission identities are initialized by the fixture, so this
does not prove production lifecycle initialization or device quiescence.

Sixteen cases cover both directions, both SP alignments, idle completion,
persistently busy PRIME, wrong task, and changed owner. Success writes exactly
the selected FLUSH bit under PRIMASK, restores the mask before the stock sleep
stub, and returns DONE only on the later idle observation. Busy state consumes
the two-step budget and then fails without another sleep. Admission/ownership
failures issue no controller writes or sleeps. All invocations reach their
return address within 3000 instructions, preserve SP/R4 and submission state,
and write only bounded stack/attempt RAM or the selected flush register.

These execution tests support relocation correctness and state separation.
They do not model SPIFI fetch latency, memory-mode transitions, concurrent IRQ
or DMA activity, full stack depth, lifecycle integration, or safe installation.
The flash page cannot be assumed executable during programming merely because
the emulator mapped it. Sixty-nine related tests pass. No device operations,
installed hooks or firmware packaging occurred; Phase 6 remains incomplete.

## Actual flush helper links into the flash extension (2026-08-31)

The existing admitted owned-flush helper, without source changes or shrinking,
now has an isolated external-flash placement experiment:
`tests/reader-flush-spifi-probe.ld`. Code/entry/constants occupy **542 bytes**
at `1402d100..1402d31e`; the linked long-call veneer reaches stock sleep at
`100168ac`. Mutable flush state remains **36 bytes at 2000d694..2000d6b8**,
the existing combined candidate's slot, not a new RAM ownership claim.
Epoch/submission pointers still target RAM. The compiler frame remains 24
bytes, excluding callers, descendants and interrupt overhead.

Two builds are byte-identical, have no unresolved globals or relocations,
and preserve the original RAM-address literals. The emitted code is inserted
into the in-memory-only secondary-extension experiment and verified bytewise;
no extended firmware file is saved. Its 542 code bytes consume 768 bytes
after explicit page padding, leaving **11,264 bytes** after that padded unit
within the extension (11,490 before padding). Stock bytes and sector erase
boundaries remain unchanged.

This test keeps RAM state separate from the flash payload. A future integrated
build must initialize that state through a verified lifecycle; zero-state
extraction is not an installed initializer. Nor is this helper relocated in
the combined production candidate. No hook, invocation, SPIFI execution or
live timing was tested. In particular, this flash-resident helper cannot be
part of a flash-update critical path while mapped access is unavailable.

The related relocation/footprint/backend suite passes 53 tests. This advances
code-placement feasibility, not loader delivery, TT sector ownership, safe
concurrent execution or rollback. No firmware source or device state changed.
Phase 6 remains incomplete.

## Same-sector MainCode extension fits 12,032 bytes offline (2026-08-31)

`tools/probe_spifi_tail.py` is an in-memory-only decoded-image experiment,
restricted by SHA-256 to stock TT 2.61 MainCode. It rejects RecoveryCode and
has no output-image, flash, SD-write or USB option. Its CLI prints a report
only, following the earlier sparse-SRAM geometry experiment's separation
between format testing and installation.

The candidate extension begins at **1402d100** and ends no later than
**14030000**, providing **12,032 bytes** within the existing main-bank erase
footprint. It explicitly fills the 252-byte gap after the original payload
with `ff`, appends the supplied bytes, pads the last page to 256 bytes, updates
the declared secondary length and refreshes its CRC. Primary descriptors,
primary CRC, addresses, entry point, and every original byte outside header
secondary-CRC/length fields remain unchanged. No old code is relocated or
hooked. Recovery is not an input accepted for modification.

Eight payload sizes from one byte through exact capacity produce deterministic
images with valid integrity, preserved stock bytes and unchanged erase range
`10000..30000`. Empty/oversized input and RecoveryCode are rejected. The stock
copy emulator also completes an untransformed 128-KiB secondary, covering the
maximum extension's length without partial-page residue. This models the stock
copy routine, not full updater admission or physical flash timing.

Fifty related tests pass. No extended image was saved or installed. This is a
larger-code placement option, not additional SRAM: mutable state and stacks
still need RAM, and code in this bank cannot be assumed available while its
flash controller leaves mapped mode. TT sector contents/ownership, actual
delivery, execution hooks, caller/interrupt dependencies and power-loss rollback
must be resolved before using this space. The existing installed monitor and
all physical storage remain unchanged. Phase 6 remains incomplete.

## Actual image headers and reproducible flash-footprint report (2026-08-31)

`tools/analyze_spifi_footprint.py` now reports payload, page-program and
sector-erase extents from a CRC-validated decoded image. It validates declared
secondary length against actual bytes, header version, aligned flash offset,
mapped-address consistency and arithmetic bounds. Nonzero transformation flags
are rejected rather than applying untransformed conclusions to another path.
Output includes the image SHA-256 and explicit false placement/capacity flags.
The tool writes no files and has no USB or programming operations.

All eight saved Main/Recovery decoded images from 2.00.00, 2.10.00, 2.50.02 and
2.61.00 have flags zero, matching the emulated branch. Their secondary sizes
are respectively `15814`, `15814`, `15824`, and `1d004`. Under the recovered
**2.61 copier model**, each requires two 64-KiB erase sectors. This does not
establish that earlier firmware versions implement identical copiers or that
an outer packaged/encrypted object can bypass its own transformation layer.

For 2.61 (all offsets half-open, relative to external flash):

| Image | Payload | Page-program footprint | Sector-erase footprint |
| --- | --- | --- | --- |
| Main | 10000..2d004 | 10000..2d100 | 10000..30000 |
| Recovery | 40000..5d004 | 40000..5d100 | 40000..60000 |

Each image has 252 programmed bytes beyond its declared payload and 12,284
bytes between payload end and erase end. The latter is not independently
persistent space: updating that bank erases it. An extension could only share
that lifecycle with explicit packaging/length/integrity and recovery support;
this report does not implement or authorize that change. Sectors outside the
two bank footprints still require TT-specific ownership/content evidence.

Thirty-eight tests pass across footprint validation, pinned driver evidence,
stock-copy emulation and comparative inventory. Negative tests reject unknown
flags, wrong lengths, invalid destinations/alignment, unsupported header version
and CRC corruption. No hardware access or firmware change occurred. Phase 6
and the full phases 3--10 objective remain incomplete.

## Stock copy execution: partial-page contents and failure ordering (2026-08-31)

`tests/test_stock_spifi_copy_emulation.py` executes the hash-pinned Thumb
routine at `100848e8` and the real erase/page geometry getters in Unicorn.
Stream seek/read and flash erase/program methods are modeled; no controller,
USB or physical flash is accessed. Header transformation flags are zero, so
these tests do not cover the encrypted/transformed branch or caller admission.
The copy routine is invoked directly with fixture headers, not via the updater.

Eight successful cases cover lengths 1, 4, 255, 256, 257, 65536, 65537 and
the current secondary length `1d004`. Every case returns within a bounded
instruction budget with restored SP. Observed erase addresses and page-write
addresses match the independently recovered 64-KiB/256-byte geometry. All
required erases happen before the first page program; payload bytes match.

For a partial last page after at least one full page, bytes beyond the new
payload retain the previous page buffer's suffix. For a first partial page,
they retain the fixture's initial stack sentinel. The routine does not clear
or pad that suffix on this branch. The program spy reads 256 bytes because
the actual backend's fixed transfer size is separately pinned in
`test_stock_spifi_backend.py`; the low-level controller is not emulated here.
Thus a four-byte final read is not evidence that the following 252 flash bytes
remain erased or untouched. Transformed images require separate analysis.

Three failure injections cover erase, first payload read, and first page
program. Each returns the supplied negative status and makes no rollback
calls. Payload-read failure occurs after sector erase; program failure stops
before the second page. This is local routine behavior, not a claim that no
higher-level recovery mechanism exists or that a failed physical write is atomic.

Eleven new emulation cases pass. The combined backend, comparative inventory
and copy-emulation suite passes 21 tests. Placement still requires exact TT
sector ownership, serialization, bounded controller waits and recoverability.
No firmware or device state changed; Phase 6 remains incomplete.

## Stock staged-image-to-flash path and destructive footprint (2026-08-31)

The TT currently enumerated as USB `001:090`, `0e41:5064`. No monitor command
was sent: `src/monitor.rs` and the installed general-read policy begin at
`10008ee0`, excluding cached flash fields at `10007aa0`. Presence on USB is
not a live flash identity/capacity observation. Reading those fields needs a
separately admitted fixed snapshot; do not widen the host check alone.

Static follow-up connects the flash backend to the updater. The only two
literal candidates into the flash object are startup's `100804bc` and
`10080538`. At `10080516`, startup passes the flash object, image table
`1001554c` and count ten to `10084ee8`. That constructor stores the flash
pointer at updater context `10005350+4`, separately from the image table at
offset eight. This is a real object relationship, not evidence that the
image table itself resides in external flash.

Updater finalization's decompiled command-9 path calls `100848e8` for image
types satisfying unsigned `(type-2)<2`, after staged-image validation. The
copy routine's raw instructions independently establish:

- Seek/read the 0x34-byte header, then seek to its primary split.
- Use header+0x28 as secondary length and header+0x30 as flash destination
  offset, rather than treating header+0x2c's mapped runtime address as that offset.
- Obtain page size from flash method +0x18 (actual backend returns 256) and
  erase geometry from +0x14 (actual backend returns 65536 and aligned base).
- Erase enough whole sectors to cover the secondary before programming pages.
- Read `min(remaining,page_size)` bytes into a stack buffer, optionally transform
  blocks according to header flags, and call flash method +4. That method always
  writes 256 bytes. The final partial page is not a four-byte flash write.

For the recorded TT main secondary at offset `10000`, length `1d004`, logical
end is `2d004`, page-write footprint extends to `2d100`, and sector erasure
extends to `30000`. These are conditional arithmetic consequences of the
recovered stock path, not a live flash operation. Tail-buffer contents beyond
the final four bytes have not been established. Do not allocate custom data in
the apparent payload suffix without accounting for the entire erase lifecycle.
Recovery needs the analogous separate bank accounting.

This explains a concrete mechanism by which updater finalization can populate
external flash while merely replacing an SD image slot need not do so. It does
not prove normal boot repeats this operation or make command 9 safe to send.
Image-admission, full caller control flow, power-loss recovery, concurrent flash
fetches and bounded error handling remain required before using this path.

Ten tests pass across `test_stock_spifi_backend.py` and comparative-flash
analysis, including pinned registration/copy exports and transfer geometry.
New relevant exports are `spifi-object-registration-raw.txt`,
`spifi-dispatch-init-raw.txt`, `spifi-context-users.txt`, and
`spifi-stage-copy-raw.txt` under the Phase 6 evidence directory. One exploratory
`spifi-device-registration-raw.txt` export covers an unrelated address range;
it is not used as registration evidence. No device commands, flash/card writes,
firmware edits or installation occurred. Phase 6 remains incomplete.

## TT-specific external-flash backend recovered (2026-08-31)

Following the additional-memory request, the TT MainCode SPIFI implementation
was traced from startup, rather than borrowing the AMPLIFi 75 programming ABI.
At `1008024c`, startup initializes a backend object at `10007a40` through
`10010d50`; at `10080258`, it initializes the flash object at `10007a80`
through `10011090`, passing that backend. Literal pools and constructor stores
establish these method mappings (Thumb tags omitted below):

| Object / offset | Target | Observed role |
| --- | --- | --- |
| backend +00 | 10010bcc | command data read |
| backend +04 | 10010c3c | command data write |
| backend +0c | 10010cb0 | status command/poll |
| backend +10 | 10010ab8 | configure memory command |
| backend +14 | 10010a84 | reset command/memory operation |
| backend +18 | 10010ab2 | return mapped base 14000000 |
| backend +1c | 10010aac | read software mode flag |
| flash +00 | 10010ef0 | aligned erase, opcode d8 |
| flash +04 | 10010f7e | aligned fixed-256-byte write, opcode 32 |
| flash +08 | 10010e04 | return cached ID pointer |
| flash +0c | 10010e8a | mapped-base-plus-offset copy |
| flash +10 | 10010e00 | return cached capacity |
| flash +1c | backend pointer | stored by constructor |

The initializer calls `10011148`, which issues opcode `9f` for three ID bytes.
It checks first byte `ef`, tests the second against mask `8f`, and stores
`1 << third_byte` at flash-object offset `24`. Thus cached identity and capacity
are predicted at **10007aa0..10007aa3** and **10007aa4..10007aa8**, respectively.
This establishes where to seek a bounded RAM snapshot, not a live identity or
capacity result. Existing installed read admission must be checked before any
request; no new MMIO command or arbitrary invocation is authorized.

The stock erase wrapper checks 64-KiB address alignment. The page writer checks
256-byte address alignment and always requests 256 data bytes. Both can leave
mapped mode, send write-enable through `100111a0`, submit their operation,
wait/status-poll and conditionally restore mapped mode. Merely calling these
methods is not a bounded safe programmer: the low-level data-write tail at
`10010c9c` loops on controller CMD bit 1 without a deadline. Other descendants,
interrupts, and concurrent fetches from flash need auditing. Constructor
`10011090` also calls status-configuration code; do not rerun it to obtain ID.

This is a concrete TT-specific programming-path lead, but no new executable
space has been certified. Missing: exact TT flash contents/free-sector ownership,
caller-level serialization, complete error restoration, bounded controller waits,
power-loss recovery and a permitted installation route. In particular, an
external-flash resident module cannot service writes safely if any necessary
instructions or constants become inaccessible when mapped mode is disabled.

Evidence exports: `spifi-driver-raw.txt`, `spifi-backend-init-raw.txt`,
`spifi-backend-literals-raw.txt`, `spifi-flash-layer-raw.txt` and associated
caller exports under `evidence/derived/firmware/phase6`. Eight tests pass across
the new stock-backend regression and existing comparative-flash analysis.
New tests verify every exported byte against hash-pinned TT stock, pointer tables,
startup calls, cached fields, transfer geometry and the unbounded polling loop.
All work was offline; no flash commands, device reads/writes or firmware changes.
Phase 6 remains incomplete.

## Additional-space follow-up: low USB bank is packet scratch (2026-08-31)

The user's priority is additional memory rather than further code shrinking.
The existing offline combined layout already uses both local SRAM banks, the
first AHB bank, and two 896-byte candidate USB-bank gaps. Latest recorded
remaining margins are 234 near-code bytes, 274 second-local bytes, 214 first-AHB
bytes, and 328/44 bytes in the USB gaps, before additional alignment and veneers.
These are fragmented link margins, not a new contiguous allocation or live proof.

New read-only disassembly resolves the twelve literal references into the
previously unclassified `2000c000..2000c800` geometric gap. All twelve load
`2000c000`. Raw routine `1000f888` writes a four-byte header there, calls
`100809e2` with destination base+4 and the supplied length, and writes a trailer
at base+length+4. Its string wrapper at `1000f8b8` supplies a computed length;
multiple consumers pass the resulting packet to `1000f8d0`.

The header's `length & 0x300` encoding does **not** clamp the copy length:
R5 retains the original R2, which also determines the trailer address. No
maximum caller length or unused suffix was established. Conservatively exclude
the whole 2-KiB gap from new resident placement; this is not a claim that the
actual buffer allocation is exactly 2 KiB. Inventory now records that distinction.
Nine targeted tests pass, including byte-for-byte raw-export checks against
the pinned stock image and the length/register evidence.

Expansion choices after this finding:

1. Finish delivery/ownership validation for the already-linked small USB gaps.
   This preserves existing functionality but does not yield a large new budget.
2. Investigate external SPIFI/U6 code placement for substantial resident growth.
   TT-specific flash contents, unused extent, programming and recovery still
   require proof; mapped address space alone is not free flash.
3. Investigate SD-loaded overlays for infrequently used operations. This uses
   the card for module storage but requires a reserved RAM window, loader and
   exclusion of concurrent execution while replacing a module. Always-live USB,
   audio and recovery paths must remain resident.
4. Reclaim or relocate stock scratch only after bounding its users and lifetime.
   This is an architectural firmware change, not simply raising a linker limit.

Exports: `usb-sram-low-gap-classification.txt`, `usb-sram-low-gap-users.txt`,
`usb-sram-low-gap-raw.txt`, `usb-sram-low-gap-writer-raw.txt` in the Phase 6
evidence directory. Ghidra's decompiler merges the packet wrapper with the
tail-called writer; raw instructions are the authority for the entry/length
claims above. No device access, firmware modification, card write or installation
occurred. Phase 6 remains incomplete.

## Alignment-entry stack costs incorporated (2026-08-31)

The stack auditor now recognizes the exact twenty-byte save-R4/LR, anchor-SP,
align-to-eight, BL, restore-SP, pop sequence. It verifies contiguous instruction
bytes and the decoded BL destination rather than trusting a function name.
Only this shape is recognized; a changed alignment mask remains an unmeasured
assembly boundary. Same-named merged assembly copies are not inferred.

For a word-aligned incoming SP this wrapper adds at most **12 bytes** (eight
saved, four alignment). Latest-build root audits now report **108 bytes** for
`tt_probe_flush_capture_entry` and **92 bytes** for
`tt_probe_completion_retire_entry`, with no unresolved descendants in their
frame-only subtrees. Existing conservative tail-frame and local-copy merging
rules remain. Twelve audit tests pass, including malformed-wrapper rejection.

These figures exclude upstream stock task frames, the persistent event-record
reservation, interrupts/preemption and live margin. `complete_stack_bound`
remains false; no available-stack claim or installation authorization follows.
No firmware bytes or device state changed. Phase 6 remains incomplete.

## Stock signal frame proof connected to current audit (2026-08-31)

The remaining signal boundary resolves to stock `100165ce`, already covered
by the hash-pinned transmit-kick frame proof: a sixteen-byte push/pop frame
and only frameless mask, task-head and PendSV-request helpers. The explicit
`verified_stock_signal_stack` entry reuses those stock identity, instruction
and call-edge checks. No additional disassembly hypothesis is needed.

The reader stack auditor now recognizes that verified numeric destination,
including a decoded exact long-call veneer. A matching symbol name alone is
not accepted, and without pinned stock evidence the call remains unmeasured.
The current capture and retirement known-frame subtotals stay **96/80 bytes**,
respectively, but neither now has an unresolved descendant in this frame-only
audit. Signal's call chain is smaller than capture's publication chain.

This does not close the task stack gate: alignment wrappers, upstream frames,
exception/preemption overhead and live margin remain separate. The list
traversal's integrity and bounded timing are also not proved by a frame cost.
Both reports retain `complete_stack_bound=false`. No firmware bytes changed,
and no device operations occurred.

## Current capture/retirement stack audit tooling (2026-08-31)

The stack auditor previously stopped on two local `tt_submission_valid`
copies with eight- and sixteen-byte compiler frames. It now explicitly reports
same-name frame variants, takes their maximum and unions their call edges.
This is conservative across copies, not an exact per-object call path. Tests
cover reversed input order and a deeper edge present only in the other copy.

ELF function aliases can now inherit a known frame only when address, section
and nonzero function size match. This resolves the public signal alias to the
24-byte `signal_event` frame and follows its body to the actual remaining
boundary, `tt_stock_event_signal`, rather than stopping at the alias. Unequal
function extents are rejected as alias evidence; unknown descendants stay
explicitly unmeasured.

Fresh latest-build regression pins **96 bytes** of known capture-chain frames
and **80 bytes** for admitted completion retirement. Tail-call frames are still
retained conservatively. Capture's stock signal subtree is unmeasured; retirement
has no unresolved descendant in this audit, but both reports deliberately keep
`complete_stack_bound=false`. Assembly entry costs, upstream stock frames,
exception/preemption overhead and actual task margin remain separate. These
figures do not authorize installation or establish remaining stack capacity.
No firmware bytes or device state changed.

## Stock task prologue and repeated no-op loop execution (2026-08-31)

`test_reader_stock_task_frame_emulation.py` now executes the hash-pinned stock
task prologue and event-5/common-tail loop, both directly and through the actual
combined event-frame wrapper. Only the stock wait call is stubbed. Two test
cases pass, each reaching three wait entries across two processed iterations.

With initial SP `10004e6c`, direct stock entry overwrites the proposed event
record at `10004e5c..10004e68` with saved-register data. This confirms that merely
admitting that address as task-stack memory is insufficient. Through the
wrapper, stock SP becomes `10004e1c`, the twelve sentinel record bytes remain
unchanged, and original LR stays at `10004e68`. A write hook rejects every
overlap with the reserved record during execution. SP is stable across the
iterations; real stock tail instructions clear the busy word each time.

This provides execution evidence for the reservation and this shallow stock
path only. Other event handlers, called descendants, interrupt frames and
maximum stack depth remain unaudited by this test. The constructor is still
unmodified: the reservation is not active on hardware, so future task hooks
must not use the fixed record address without activating the entry wrapper
and satisfying the remaining integration gates together. Firmware bytes are
unchanged; no device operations occurred. Phase 6 remains incomplete.

## Task-facing claim and retirement integrated in emulator (2026-08-31)

The chain harness now uses the latest `--with-completion-retire-task` image,
including the guarded generic retirement and dedicated bound-completion
adapter. Four new cases exercise real initializer/flush/capture/publication,
the admitted event-claim entry, generic retirement rejection, and admitted
completion retirement across both directions and initial stack alignments.
All **78 linked-chain tests pass**.

The fixture reserves the exact private record address `10004e5c`. The actual
claim entry returns STALE while preserving owner epoch 7. Generic retirement
rejects this completion without changing state. Missing quiescence, unclaimed
or mismatched records and duplicate retirement are rejected; independently
authorized exact retirement clears only the selected owner/binding/record.
The admission adapters acquire/restore their own masks; the harness no longer
supplies that guard for those calls. Resolve-only checks still use the internal
entry under an explicit fixture guard.

Entry symbols are verified against the fresh ELF. The claim address `20003914`
is its alignment wrapper, not the C body (`20003928`); the fixture assertion
was corrected accordingly before the passing run. No firmware bytes changed.
This remains modeled hardware with stubbed sleep/wake and a fixture-owned
record reservation, not stock-task frame/hook integration or DMA quiescence.
Memory/loader/live gates remain open; no device operations occurred.

## Separate admitted completion-retirement entry (2026-08-31)

Opt-in `--with-completion-retire-task` extends the guarded generic-retirement
variant. The completion-specific adapter is 130 bytes including its ten-byte
cross-bank veneer at `2000db3c..2000dbbe`; two alignment bytes precede a
20-byte entry at `2000dbc0..2000dbd4`. This leaves **44 bytes** in the second
USB-gap candidate. Existing binary sections are unchanged and repeated builds
match. The adapter has an eight-byte local frame; the alignment entry adds
8/12 bytes before the completion-core subtree, not a complete stack bound.

It requires the exact stock context and private event-record reservation,
independent trusted quiescence==1, privileged USB-task context, and acceptable
interrupt masks. The original PRIMASK guard surrounds the real bound-completion
retirement commit and is restored before return. The alignment entry preserves
the original incoming SP. There is no generic-event fallback or host flag that
supplies quiescence, and no stock task callsite is activated.

Fifty-two actual-ARM emulator cases pass: both directions, initial stack
alignment 0/4, successful retirement, and rejection for missing authorization,
bad context/pointer/task/index, masks/privilege/handler state, unclaimed record
or mismatched serial. Admission failures never invoke the internal retirement
core; record failures leave all state unchanged. Success clears only the selected
submission/binding and active/private event, preserving the opposite transfer.

The fixture supplies the claimed state and independent quiescence; it does not
prove DMA stopped or establish a production-safe invocation site. Caller/hook
coverage, full stack bounds, SRAM ownership, loader delivery and live validation
remain open. No device operations or installable package was produced. Phase 6
remains incomplete.

## Generic retirement binding hazard and guarded variant (2026-08-31)

Found an integration hazard in the legacy generic task-retirement entry:
`tt_events_retire` clears the active/private event but has no knowledge of
submission/completion bindings. Calling it on completion event 2/3 can orphan
the binding while leaving its submission occupied. This is an offline entry;
no stock hook was installed. Earlier generic-only tests did not cover this
cross-subsystem invariant.

New opt-in `--with-bound-retire-guard` extends the capture-task build. Its
212-byte guarded adapter occupies `2000da68..2000db3c`, leaving **196 bytes**
in the second USB-gap candidate. The same context/private-record/task/mode/mask
admission is retained; completion-code rejection happens under the same guard
as retirement. The existing 20-byte entry redirects its BL to this adapter.
Every other previous binary byte is unchanged; repeated builds match.

Fourteen emulator cases reproduce legacy orphaning for event 2/3 and verify
that the guarded entry rejects those events without changing any event bytes,
submission or binding. Ordinary event codes 1,4,5,6,7 still retire, across both
stack alignments. No automatic completion retirement is substituted: bound
events must use the separately authorized completion-specific path.

The old generic body remains linked for baseline comparison but must NOT be
called directly by future completion-aware hooks. Legacy build variants lack
this guard and are not completion-aware installation candidates. Full caller
coverage and an admitted completion-retirement path remain required, along
with hardware quiescence, SRAM ownership, delivery and live gates. No device
operations or installable package was produced; Phase 6 remains incomplete.

## Executed claim, stale resolution and retirement (2026-08-31)

Four new chain scenarios execute the actual event-pump claim and completion
resolve/retire routines after real initialization, modeled flush, capture and
publication. Both directions and initial stack alignments are covered; all
**74 linked-chain tests pass**. Entry addresses are checked against the fresh
ELF's exported symbols before emulation, and event-code bytes are loaded from
that same combined build.

Before claim, a fabricated copy of the queued record cannot retire ownership.
Actual claim returns STALE because current epoch is 8 while the completed
owner/event retains epoch 7. Resolution recovers that original token. A missing
independent retirement authorization or mismatched record leaves all submission,
queue, binding and private-record bytes unchanged. Separately authorized exact
retirement clears only the selected submission, binding, active record and
private copy; duplicate retirement is rejected. The opposite submission and
completed flush attempt remain unchanged. Retirement generates no additional
controller access or acknowledgement.

The harness supplies exclusion around internal resolve/retire calls and an
independent fixture quiescence value. This is NOT a production retirement
admission adapter, real hardware quiescence proof or authorization to dispatch
stale work. Safe hook/caller coverage, stack limits, DMA, loader/ownership and
live gates remain open. Firmware bytes are unchanged; no device operations
occurred. Phase 6 remains incomplete.

## Executed flush failure and yield-boundary cases (2026-08-31)

The real ARM chain now has 24 additional fault-model cases: both directions
and incoming stack alignments, with stuck FLUSH/PRIME/STAT, deadline expiry,
epoch advance or submission replacement between flush turns. All **70 linked
chain tests pass**. No firmware bytes changed.

Stuck FLUSH/PRIME consumes the final permitted read turn and yields; a later
invocation detects zero budget and fails without another register read/write
or sleep. Active STAT also issues one bounded re-flush before that failure.
Deadline/epoch/owner changes terminate on the second invocation before further
controller access. A repeated invocation remains FAILED without I/O or sleep.
Capture rejects every failed attempt without reading/acknowledging COMPLETE;
the selected submission remains occupied, the opposite slot is unchanged,
and no event or binding is created. An injected replacement keeps its new
serial while the failed attempt retains its original owner. The task adapter
wakes on the rejected capture; the flush attempt carries FAILED, while global
submission/events failure fields remain unchanged in these modeled cases.

This verifies bounded software failure sequencing under explicitly injected
register/state behavior. It does not model autonomous DMA completion, real
interrupt preemption, timer progress or recovery/retirement after failure.
Safe stock-hook integration, loader delivery, ownership and live Phase 6
gates remain open. No device traffic, packaging or installation occurred.

## Executed initializer-to-flush-to-capture chain (2026-08-31)

The linked-chain emulator now loads the actual initializer, task admission,
five-argument alignment entry, USB-gap flush entry/helper, and capture chain.
Sixteen additional cases start with zero attempt storage and execute the real
initializer with a two-turn budget, rather than fabricating a DONE attempt.
They cover both directions, incoming stack alignment 0/4, normal publication,
wake failure, no pending bit and queue overflow. All **46 chain tests pass**.

The first flush turn writes exactly the selected ENDPTFLUSH bit and calls the
modeled sleep with interrupts restored. Only the second turn reads FLUSH,
STAT and PRIME; the modeled registers return idle and the actual helper marks
DONE with zero steps remaining. Capture then follows the previously tested
publication/W1C path. The original fifth argument, SP and R4-R8 survive each
stage; the opposite submission remains untouched. The attempt is initialized
at the sampled current tick, retains its original owner epoch 7 and cancellation
epoch 8, and is not reset or implicitly released by capture.

Each invocation is limited to 2,000 emulated instructions. Sleep and RTOS wake
are stubs; register reads deliberately model successful hardware flush. This
tests the software sequence but supplies no DMA-quiescence evidence, real
timebase liveness, interrupt preemption, retirement proof or safe hook location.
Firmware bytes did not change and no device operations occurred. Phase 6's
hardware, loader and installation gates remain open.

## Capture-task stack alignment entry (2026-08-31)

The opt-in capture-task build now includes a 20-byte alignment entry at
`2000da54..2000da68`, leaving **408 bytes** in the second USB-gap candidate.
It saves R4/LR, anchors the original stack, aligns SP down to eight bytes,
calls the task adapter with R0 unchanged, then restores the exact original
SP and R4. Stack cost is 8/12 bytes for incoming SP modulo eight 0/4.
No existing stock callsite is changed; quiescence remains a trusted input.

The real linked-chain emulator now checks C-entry stack alignment and saved
R4-R8 in addition to original SP and PRIMASK. Sixteen new wrapper cases cover
both directions and initial alignments through success, wake failure,
stale-owner rejection and absent pending bit, comparing complete outcomes
against direct aligned calls. Prior linked sections remain byte-identical and
the wrapper's instructions, BL target and bounds are pinned. Thirty-one
targeted emulation/layout tests pass.

This establishes the wrapper's ABI behavior in the model, not total USB-task
stack sufficiency or a safe hook location. Hardware preemption, actual RTOS
wake, DMA/quiescence, loader delivery and memory ownership remain unproven.
No device operations or firmware packaging occurred; Phase 6 stays incomplete.

## Linked capture/publication chain execution (2026-08-31)

The emulator now executes the actual task adapter, completed-flush stage,
pending-bit handler, cross-bank veneer and completion publication core from
a fresh `--with-flush-capture-task` build. Only the RTOS signal is stubbed;
ENDPTCOMPLETE is modeled as a selected-bit W1C register. The source attempt
is initialized as an already completed flush with independently supplied
quiescence. This does not emulate the preceding hardware flush.

Fourteen scenarios cover both directions with successful/failed wake, absent
pending bit, changed epoch, expired deadline, wrong saved owner and full event
queue. At each actual acknowledgement store, the harness asserts that the
submission is DONE, the binding and queue record already exist with original
epoch 7 (not cancellation epoch 8), and only the selected bit is written.
No-pending keeps the submission ARMED; stale attempts never access COMPLETE;
queue overflow leaves the modeled completion bit pending with sticky failure.
Wake failure retains the published record/binding. Every case preserves the
opposite slot, original flush attempt, SP and final unmasked PRIMASK.

All fourteen linked-chain cases pass. They are bounded to 2,000 emulated
instructions each. Firmware bytes are unchanged. There is no modeled DMA,
interrupt preemption, bus fault, real semaphore or hardware quiescence; these
results do not close installation/live gates. No device operations occurred.

## Compiled capture-task execution checks (2026-08-31)

`tests/test_reader_capture_task_emulation.py` executes the actual combined
176-byte capture-task adapter in Unicorn's ARM M-class mode. Sixteen cases
cover invalid quiescence values, exception/unprivileged contexts, inherited
PRIMASK/BASEPRI/FAULTMASK, out-of-range/wrong tasks, all three capture results
and both wake results. The capture and signal callees are explicitly stubbed;
this is adapter control-flow evidence, not USB/RTOS or quiescence emulation.

Every returning case preserves SP, R4-R6 and the original PRIMASK. Hooked
callee entries verify capture runs masked with epoch/tick/quiescence arguments
`8,9,1`, while wake runs unmasked. Invalid admission makes no callee calls;
NONE skips wake; ERROR/PUBLISHED wake. Wake failure sets only the two failure
fields under exclusion. Sentinel owner/event data remains untouched, and a
memory-write hook rejects writes outside the exact 16-byte local stack frame
and those two failure fields. Execution has a 300-instruction ceiling.

The emulator dependency is pinned in `tests/requirements-emulation.txt`
(`unicorn==2.1.4`), installed only in the temporary testing environment.
Reproduce with pytest and that requirements file installed. Tests import it
directly rather than silently skipping the checks when unavailable.
The emulation, exact ARM layout and native ownership subset passes **26 tests**.
Firmware bytes were not changed in this step. No device traffic or installation
occurred; hardware timing, interrupt preemption, actual callees and all live
Phase 6 gates remain outside this evidence.

## USB-task capture admission and post-guard wake (2026-08-31)

Opt-in `--with-flush-capture-task` adds a 176-byte adapter at
`2000d9a4..2000da54`, leaving **428 bytes** in the second USB-gap candidate.
Existing extracted sections are byte-identical to the preceding variant;
repeated builds match. No stock callsite is patched.

The adapter requires trusted quiescence==1, privileged thread mode, zero
BASEPRI/FAULTMASK and no inherited PRIMASK. Under a saved-PRIMASK guard it
requires current task index below 16 and equal to the registered USB task,
then samples epoch/tick and invokes completed-flush capture. It restores the
saved mask before signaling the event consumer. Non-attempts and NONE do not
signal; PUBLISHED and ERROR do, since an error can follow publication but
failed acknowledgement. Signal failure reacquires exclusion and marks both
submission/events failed without releasing or clearing ownership.

Ten targeted native/ARM tests pass, including exact register admission,
guard/restore ordering, both call destinations, error-wake branches, failure
stores, literals, deterministic layout and unchanged baseline bytes. Its local
frame is 16 bytes, excluding callees and exceptions. The C entry requires
eight-byte AAPCS alignment; no stock-task alignment shim is supplied here.

This is not a hardware quiescence producer: the proof input must come from
the future guarded lifecycle, not the host or a lone register observation.
Stock acknowledgement replacement, retirement integration, stack/caller
proof, gap ownership, loader delivery and live gates remain open. No device
operations or installable package was produced. Phase 6 remains incomplete.

## Loader-prefix read-path lead resolved to MainCode table (2026-08-31)

Revisited the saved-image/U6 distinction rather than assuming the AMPLIFi 75
loader proves TT fourth-element support. The existing corpus report documents
that images 0/1 contain Main/Recovery secondary banks, not the TT's U6 bootcode
prefix. The Phase 5 snapshot reader covers stock MainCode at
`14010000..1402d004`, not the preceding bootcode range.

A fresh all-alignment scan of image-0 loaded payloads for values in
`14000000..14010000` identified a word-aligned primary literal at `10086164`
containing `1400ffa8`. Tracing its consumer establishes that this is NOT a
read from the boot prefix: `1008609a..100860a2` bounds unsigned `(R1-23d)`
to 0..5. Instructions at `100860a4..100860a8` then read one byte from
`1400ffa8 + R1 - 5`, exactly `140101e0..140101e5`, within the known MainCode
secondary bank. The literal's value alone had suggested the wrong domain.

Raw exports and byte-pinned tests preserve the guard, address computation,
six accepted effective addresses and wraparound exclusion. This resolves only
this lead; unaligned candidates, computed addresses and other access paths
are not ruled out. It supplies neither a U6 dump nor loader-time ETB proof.

Next delivery alternatives remain TT-specific read-only loader acquisition or
an admitted post-load copy whose source storage and initialization ordering
are explicitly accounted for. Do not use this table read as authorization to
expand the installed reader into U6. No device traffic, new read command,
packaging or installation occurred.

## Completed-flush capture stage in combined ARM build (2026-08-31)

`--with-flush-capture` extends the completion-ack variant with an 80-byte
internal stage at `2000d954..2000d9a4`, leaving **604 bytes** in the second
USB-gap candidate. It shares the native readiness predicate (completed/issued
flush, direction, current epoch, original deadline and independent quiescence)
and forwards the saved owner from the actual flush state at `2000d694`.

The compiler emits a 16-byte local frame, restores it, then tail-branches from
`2000d99c` to the existing capture handler at `2000d880`. R0 holds direction,
R1/R2 the saved token, R3 the validated quiescence value. Thus this local frame
does not accumulate with the handler's 24 bytes. This is not a complete stack
bound, and the future trusted caller must satisfy AAPCS alignment and hold
lifecycle exclusion throughout; there is no guard/admission or wake here.

Repeated combined builds match, all previous extracted binaries are unchanged,
no unresolved symbols or relocations remain, and the direct branch, owner-load
sequence, state literal and section bounds are pinned. Ten targeted tests pass.
The broader reader/USB-SRAM/alias suite passes **773 tests, 298 deselected**.

No packaging, stock-hook activation or device operations occurred. Hardware
quiescence/attribution, task wake and retirement integration, gap ownership,
loader delivery/ETB configuration and live validation remain open. Phase 6 is
not complete; these offline artifacts are not authorized installation images.

## Completion capture in the combined offline image (2026-08-31)

New opt-in `build_ahb_state_probe.sh --with-completion-ack` extends the USB-gap
flush variant. It extracts `completion-ack.bin` at `2000d880..2000d954`:
**212 bytes**, leaving **684 bytes** in the second gap. Every previous binary
section remains byte-identical; repeated combined builds match. It uses the
existing completion-ingress veneer at `20003d58`, whose Thumb destination is
`10089c85`, rather than allocating another ten-byte veneer.

Naming the isolated input section added two trailing alignment bytes to that
measurement: isolated output is now 224 bytes (212 code/literals, ten veneer,
two padding), not the preceding 222-byte layout. Combined regression permits
only the BL relocation to the existing veneer and omission of the isolated
veneer/padding. All remaining bytes match exactly. The 24-byte local frame is
unchanged; it does not establish a complete task-stack bound.

Ten targeted native/ARM/combined tests pass. This is offline linkage, not a
new active callback or packaged firmware. Quiescence/attribution, guarded
admission and wake/retirement integration, SRAM ownership, loader-time ETB
configuration, delivery and live validation remain required before installation.
No USB traffic, device writes or SD operations occurred. Phase 6 is incomplete.

## Pending-completion capture ARM fit (2026-08-31)

The cancellation-side completion capture now has an isolated ARM measurement
at `2000d880..2000d95e`: **222 bytes**, leaving **674 bytes** in the second
896-byte USB-gap candidate. This is not appended to the combined image or
delivered to the TT. Existing combined section addresses remain unchanged.

The header takes a trusted build-time publication callback; the native fixture
binds the original completion core, while the ARM probe delegates to the shared
`tt_probe_completion_publish` at Thumb `10089c85`. A ten-byte linker veneer
bridges the banks. No duplicate completion core or new state is allocated.
The probe uses actual combined submission/events/binding addresses verified
against a fresh `--with-usb-gap-flush` build. Its compiled frame is 24 bytes,
excluding the publication subtree, future caller and exception frames.

Nine native/ARM tests pass, checking deterministic linkage, no unresolved
symbols/relocations, fixed MMIO/state literals, exact veneer target, and
read/publication/selected-bit W1C/barrier order. Native tests retain both
directions, stale-token rejection, pending-bit absence, read/write failures,
queue overflow and no implicit ownership release.

This internal entry assumes trusted quiescence/attribution and common lifecycle
exclusion. Its MMIO wrappers do not recover from bus faults. It neither proves
quiescence nor supplies admission, task wake, retirement or a stock IRQ hook
replacement. Stock acknowledgement must not run alongside it. SRAM ownership,
ETB configuration at load time, loader delivery, lifecycle integration and live
gates remain open. No device access, packaging or installation occurred.

## Five-argument initialization alignment entry (2026-08-31)

Added `tt_probe_flush_begin_entry`, a 30-byte Thumb wrapper for the admitted
initializer. It preserves R4/LR, anchors original stack position, aligns SP
down to eight bytes, reserves eight outgoing argument bytes and copies the
fifth incoming argument (steps) from the original SP. Direction, token serial,
token epoch and timeout remain in R0..R3. It calls the task admission adapter,
then restores the exact original stack and saved registers. R12 is scratch.

The optional combined variant places `flush-begin-entry.bin` at
`20003f0c..20003f2a`, leaving **214 first-AHB bytes** (212 after rounding a
future allocation to four-byte alignment). Existing section addresses and the
328-byte USB-gap margin are unchanged. Combined and isolated wrapper bytes
match, including BL target `20003e8c`. No stock callsite is patched.

For incoming SP modulo eight of zero/four, wrapper stack cost is 16/20 bytes.
Together with admission (32) and initializer (36), the known initialization
path subtotal is 84/88 bytes before the future caller and exception frames.
This does not prove full USB-task stack sufficiency. Incoming SP must remain
word aligned with a valid private fifth-argument slot; the wrapper is not an
arbitrary-pointer validator. Runtime memory ownership, loader delivery and
complete lifecycle/hook checks remain open.

Ten targeted tests pass: exact wrapper bytes, branch target, both alignment
cases in a conditional stack model, untouched caller argument/saved slots,
deterministic combined linkage, admission and native ownership behavior. No
device access, packaging or installation occurred. Phase 6 remains incomplete.

## Flush initialization USB-task admission linked (2026-08-31)

The optional USB-gap variant now includes `flush-begin-task.bin`, 128 bytes
at `20003e8c..20003f0c`, leaving **244 first-AHB bytes**. Its output is identical
to the isolated admission adapter. Previous helper/state addresses and the
328-byte USB-gap margin remain unchanged; completion-baseline binaries remain
byte-identical across the combined build comparison.

The adapter rejects direction outside 0/1, exception mode, unprivileged thread
mode and nonzero BASEPRI/FAULTMASK. It preserves PRIMASK, rejects inherited
masking and, under exclusion, requires current task index below 16 and equal
to the registered USB task ID. Only then does it sample the shared epoch and
stock RAM tick counter and invoke the one-shot initializer. The original
PRIMASK is restored on every post-mask return path. There is no sleep, USB
register write, descriptor release or host command registration.

Compiled frame is 32 bytes; the called initializer adds 36, giving a known
68-byte subtotal before future caller/exception costs. The fifth incoming
argument is loaded at frame+32, then now/timeout/steps are forwarded on the
outgoing stack. The C entry requires an eight-byte-aligned AAPCS caller; this
is NOT an alignment shim for a direct hook into the stock task's misaligned
stack. Future integration must meet that ABI before invocation. Tokens and
budgets are trusted lifecycle inputs, not host-controlled arguments. Clock
sampling does not establish timebase liveness while cancellation is pending.

Eight targeted native/ARM/combined tests pass. They pin argument forwarding,
call destination, mask instructions, fixed state literals, deterministic code
and memory limits. No stock task calls this adapter yet. Gap ownership,
loader delivery, pending-bit retirement, task integration and live validation
remain open; no device access or installation occurred.

## One-shot initializer in combined first-AHB space (2026-08-31)

The `--with-usb-gap-flush` offline variant now also links the one-shot
initializer at `20003d74..20003e8c`, immediately after the event router.
It occupies **280 bytes**, leaving **372 bytes** in the first-AHB tail.
The relocated flush code/state retain their previous USB-gap addresses and
328-byte remaining margin. Existing completion-variant binaries remain
unchanged. The new `flush-begin.bin` matches the isolated initializer build
byte-for-byte, with resolved references to actual submission and flush state.

The initializer is an internal entry taking trusted direction, saved token,
epoch, tick origin, duration and step budget. It does not perform MMIO,
sample a tick itself, or acquire the shared guard. Its caller must supply
valid AAPCS stack alignment and lifecycle exclusion. Compilation uses a
36-byte static frame, no calls, and no hidden memcpy/library dependency.
This frame excludes its future caller and any exception frames; it is not
a complete task-stack bound. No stock hook calls the entry.

Nine targeted native/isolated/combined tests pass, including deterministic
builds, exact code/state geometry, unchanged baseline binaries and no
unresolved symbols/relocations. This is a combined offline ELF/extraction,
not a loader-packaged firmware. Remaining task admission, cancellation
retirement/pending-bit handling, SRAM ownership and delivery gates still
precede live installation. No device access occurred; Phase 6 remains open.

## Flush helper in the combined offline image (2026-08-31)

`build_ahb_state_probe.sh --with-usb-gap-flush` now extends the completion
variant with the existing submission-owned flush helper at `2000d480`.
Every previously extracted binary section remains byte-identical; repeated
combined builds also match. The helper's epoch aliases the actual combined
epoch at `200023e8`, and submission ownership refers to the actual 32-byte
state at `20003cac`, not an independently allocated test duplicate.

Combined code is **532 bytes**, ending at `2000d694`. The 36-byte explicitly
zero-initialized state follows immediately through `2000d6b8`, leaving
**328 bytes** in this gap. The earlier isolated build used 580 total bytes;
the combined build uses 568 because it reuses the already-existing stock-sleep
veneer at `20003580`, saving ten code bytes and two alignment bytes. Regression
comparison permits only the changed BL target and own-state address literal,
plus omission of that duplicate veneer; all other helper bytes are identical.

Near/second/first-AHB layouts remain unchanged, including 652 free bytes after
the event router. Linker assertions bound the USB-gap state below `2000d800`;
no unresolved symbols or relocations remain. New extraction files are
`usb-gap-flush.bin` and `usb-gap-flush-state.bin`. These depend on the rest of
the combined image, including its shared sleep veneer, and must NOT be used
interchangeably with the standalone sparse-element experiment's bytes.

Ten targeted combined/native/isolated ARM tests pass. The builder remains an
offline relinker: no TMF/card packaging, new callback activation, initialization
hook, device request or installation occurred. State remains invalid until a
future admitted initializer binds a flush attempt. Gap ownership, loader-time
ETB configuration, TT loader acceptance, pending-bit handling and task/IRQ
integration remain required before installation. Phase 6 is not complete.

## CREG configuration provenance: reset default, not a traced ETB write (2026-08-31)

Scanned every source alignment in all three primary payloads and the secondary
object for CREG address literals `40043000..40043400`. Only two candidates
exist: literal `1000eff8` is `4004311c` (DMAMUX), and `10011910` is
`40043004` (CREG0). Read-only Ghidra tracing identifies their consumers at
`1000efe0` and `100118f8`. Raw instructions show read/modify/write at offset
zero from those addresses, not ETBCFG at `40043128`. The DMA selection helper
calculates a bit shift, not a register-address offset.

An additional literal scan of the ETBCFG peripheral bit-band alias interval
`42862500..42862580` (including one-past-end) finds no candidates. These are
peripheral aliases, distinct from the SRAM-byte aliases audited earlier.
Negative searches do not exclude MOVW/MOVT synthesis, computed bases, indirect
calls, ROM/loader writes or debug access.

Local NXP UM10430 section 10.4.8/Table 95 documents ETBCFG bit zero reset value
one (AHB SRAM interface); zero selects ETB use of the bank. No explicit main
image write selecting ETB or SRAM was established on the inspected paths.
Working stock USB descriptor traffic is consistent with AHB access in normal
operation, but is not a measured ETBCFG value and does not establish loader-time
configuration. Do not describe the reset default as an acquired live register.

**Remaining delivery requirement:** fourth-element loading needs evidence that
AHB access is selected before the destination copy. A guard that executes only
after the loader has copied into this bank would be too late to protect that
copy. If actual TT loader verification is unavailable, an alternative is a
bounded early initialization copy from an already loaded region, admitted
before any gap access; its source storage cost, initialization ordering and
runtime ownership still need design. No guard or new register access was
installed here.

Evidence: `usb-gap-creg-literal-users.txt`, `usb-gap-creg-nearby-raw.txt` and
`tests/test_usb_gap_creg.py`. Twenty-three targeted CREG/audio/alias/sparse-load/
ARM-fit tests pass. The CREG tests pin the full stock image, exact positive
literal inventory, raw offset-zero accesses and absence of direct peripheral
alias literals. No device access or firmware installation occurred; Phase 6
remains incomplete.

## Audio completion descriptor indices bounded conditionally (2026-08-31)

Traced actual descriptor completion handlers, not just their startup arrays.
OUT handler `1000befc` accepts event 2, loads byte index context+0x3a,
and selects context+0x34 base plus index*32. Its update at `1000bf7a..bf8c`
increments and masks the published index with three. IN handler `1000c0b4`
accepts event 3 and similarly uses halfword context+0x40 with base context+0x30;
`1000c0ee..c100` publishes its incremented index modulo four. Arm initialization
zeros the respective indices at `1000bdea` and `1000be2c`.

Given the previously established bases (`2000d400`, `2000d800`), valid initial
indices 0..3 and intact/noninterfered context, induction keeps descriptor
selection inside each 128-byte array. Completion stores through descriptor
offset 0x1c remain inside those arrays. This closes these specific computed
descriptor-write paths relative to the two adjacent 896-byte gap candidates.
It does not prove all context writers, callback reentrancy, payload-buffer
bounds or whole-device DMA ownership. In particular, increment and mask are
separate publications and the OLD index is used before masking: an already
invalid index four would select the first byte of the following gap.

The initial attempt to follow `1000be7e` and `1000c018` reached audio ring-copy
helpers rather than descriptor handlers; their decompilations are retained
in `usb-gap-audio-completion.txt` but are not treated as descriptor-index proof.
The containing raw export `usb-gap-audio-completion-raw.txt` supplied the actual
handler evidence above. Regression tests compare every exported byte against
the pinned image, pin indexing/publication instructions, exercise repeated
transitions from all four valid indices, and include the invalid-index
counterexample so the result remains explicitly conditional.

Thirteen targeted audio/index/alias tests pass. No image packaging or device
traffic occurred. Phase 6 remains incomplete; CREG/ETB setup, remaining owner
paths, loader acceptance and integrated task/IRQ lifecycle are still open.

## USB gap bit-band alias audit (2026-08-31)

Generalized the existing pinned-stock alias scanner with optional target
ranges while preserving its first-AHB-tail default. Every byte alignment in
each primary payload and the secondary payload is scanned independently;
descriptors and cross-payload byte combinations are excluded. CLI supports
`--start` and `--end`; the target must lie within the architectural SRAM
bit-band window. This validates address arithmetic, not physical RAM presence.

For `2000d480..2000d800`, the alias interval is
`221a9000..221b0000`. There are **zero interior literal candidates** and one
included one-past-end candidate: secondary address `14013312` contains
`221b0000`, corresponding to byte `2000d800`, bit zero. Read-only Ghidra
classification leaves its four bytes undecoded and reports no references.
It is retained as unresolved boundary data, not declared an instruction or
a pointer. It does not directly identify an owner inside the gap, but computed
arithmetic from a boundary remains outside this scan's proof scope.

For `2000d880..2000dc00`, alias interval `221b1000..221b8000`, there are no
literal candidates including the one-past-end boundary. Neither result proves
runtime non-use: computed addresses, mutable pointers and DMA remain separate
obligations. The scanner continues to report `placement_authorized=False`.

Evidence: `usb-gap-bitband-classification.txt` in the Phase 6 directory and
`tests/test_usb_gap_bitband.py`. Twenty-three targeted tests pass, preserving
the original 96-candidate AHB scan and exercising both USB gaps, all eight
bit positions at both ends, four source alignments, boundary inclusion,
payload fragmentation, malformed ranges and unknown-image rejection.

Next ownership work should follow computed USB/audio descriptor writers and
CREG ETBCFG setup rather than repeat these literal scans. Fourth-element TT
loader acceptance and combined lifecycle integration remain open. No memory
policy, linked artifact, device state or installation was changed this turn.

## Sparse fourth-element delivery experiment (2026-08-31)

New `tools/probe_usb_gap_element.py` constructs an experimental fourth primary
load element **in memory only**. Its fixed destination is `2000d480`, with
nonempty payload bounded by `2000d800`. It inserts a 12-byte descriptor at
the old third element's next-offset position, followed by the new payload,
changes header count from three to four, moves the primary/secondary boundary
and refreshes integrity fields. All three original descriptors and loaded
payloads remain byte-identical. The old trailing primary padding and complete
secondary object are preserved at their shifted positions.

This avoids extending the third element across unimplemented addresses and
USB descriptors: the new element describes only the selected gap, not a
contiguous zero-filled range from the first AHB bank. CLI output is a report
only; it offers no image-output or installation option. The API accepts only
the pinned stock image, not the currently installed custom image.

Tests insert the actual isolated flush code, alignment bytes and zero state:
580 destination bytes ending at `2000d6c4`, with total decoded-image growth
of **592 bytes** including the descriptor. Every original byte is compared at
its corresponding position, permitting only header split, primary CRC and
element count to change. Synthetic boundary lengths also cover byte/word and
128-byte chunk edges, exact capacity, invalid lengths and unknown stock.

Comparative AMPLIFi 75 loader bytes at `1f08` and `1f96..1fa8` show a
header-supplied element count and descriptor-next-offset loop, not a hardcoded
three-element count. The existing comparative dump hash is pinned in a new
regression. This supports format plausibility only: it is not the TT loader,
does not verify its source-seek implementation or validate the actual TT's
fourth-element handling, and does not prove ETB configuration at copy time.

Seventeen targeted geometry/link/comparative tests pass. No installable TMF,
card image or device write was produced. Remaining gates: verify TT loader
delivery (or establish a bounded initialization-copy alternative), gap runtime
ownership and aliases, ETB configuration, combined-image integration and
Phase 6 task/IRQ lifecycle correctness before any installation. The sparse
experiment is not itself evidence that Phase 6 is complete.

## Smaller USB gaps: computed index audit and offline fit (2026-08-31)

Raw helper `100118e4` computes `2*(endpoint & 15) + bool(endpoint & 0x80)`.
All byte inputs yield indices 0..31. The transfer builder `10011a74` uses
that index with 32-byte dTD stride and 64-byte queue-head stride; it does not
locally impose startup's twelve-entry bound. Conservatively reserving all
indices covers `2000c800..2000d000` and `2000d000..2000d400` respectively.
This removes `2000cb00..2000d000` and `2000d180..2000d400` from immediate
placement leads. It does NOT prove endpoints beyond five are used: a complete
caller-bound proof could narrow this exclusion later. The manual's 2-KiB list
alignment alone was not treated as a 2-KiB allocation requirement.

Two 896-byte leads remain outside these index envelopes and below update
scratch: `2000d480..2000d800` and `2000d880..2000dc00`. The first has zero
literal candidates; the second has four, all covered by a BLT followed by
MOVS in the existing raw classification (`1000c586`, `100801d8`, `10086370`,
`10086b74`). This is negative literal evidence, not proof against computed,
DMA, alias or dynamically installed owners. ETB mode remains incompatible.

An isolated linker experiment places the existing submission-owned flush
helper in the first gap. Code occupies `2000d480..2000d69e` (542 bytes),
followed by two alignment bytes and 36 zero state bytes at
`2000d6a0..2000d6c4`. Total is **580 bytes**, leaving **316 bytes** before
`2000d800`. Repeated builds are identical and have no unresolved symbols or
relocations. This is not a combined build, loader-delivery artifact, installed
hook or ownership authorization. It demonstrates relocation fit without
shrinking functionality; combined integration would also need to account for
callers and any additional veneers.

The pre-existing AHB-only flush test still expected the older unowned helper
(398 code + 28 state bytes). Updated measured pins for the already-present
ownership checks are 542 code bytes at `20003d74..20003f92`, two alignment
bytes and 36 state bytes at `20003f94..20003fb8`, leaving 72 projected AHB
bytes. C frame remains 24 bytes, excluding entry/callees. The actual combined
completion build is unchanged and still has 652 free AHB bytes because this
flush helper is not appended to it. Older size entries below are historical.

Twenty targeted tests pass, including native ownership behavior, both ARM
placements, image-pinned instruction exports, exhaustive endpoint-byte index
arithmetic and inventory exclusions. Files: `tests/reader-flush-usb-gap-probe.ld`,
`tests/test_reader_flush_usb_gap.py`, `tests/test_usb_sram_index_envelopes.py`.
Next required checks are runtime owners/aliases of the two gaps and a loader
strategy that does not overwrite intervening USB descriptors. No device
access or installation occurred; Phase 6 remains incomplete.

## Upper USB SRAM is update scratch, not an untouched tail (2026-08-31)

Follow-up resolves the concrete USB reader behind the newly found `2000dc00`
buffer. `100845d0` calls stream vtable slot zero with the original destination
and requested length, then checks the returned count; this post-read check is
not a destination-capacity limit. USB stream getter `1000ba08` returns
`10008d8c`. Initialization at `1000ba8a` calls `1000b9c8`, which installs
vtable `1000bb20`; its first method is Thumb `1000b7bd`.

That method preserves the requested total and repeatedly calls the ring-copy
helper `1000b75e`. After each successful chunk it subtracts the count from
remaining bytes and advances the destination (`1000b800..1000b806`). The
ring helper limits each chunk to availability and remaining request, not the
total destination capacity. Thus the small USB receive ring is not evidence
that the update scratch allocation is small.

The two inspected update-command paths read a word count and request count
times four bytes at `2000dc00`, without an intervening capacity comparison.
The known caller of update dispatcher `10084a5c` is `100877f0`; its stream
selection includes the USB getter above. These paths do not establish a safe
upper bound below `20010000`. As a simple arithmetic witness, a successful
257-word read would end at `2000e004`, overlapping an allocation at `2000e000`.
This is not a live overflow result or a claim that every protocol state admits
that message; no such request was sent.

**Placement decision:** conservatively exclude `2000dc00..20010000` while
this stock update path remains unchanged. Do not place always-resident monitor
code there based on packet size, silence during normal playback or a host's
usual update chunk size. Reclaiming it would require a proven protocol bound,
bounded scratch relocation, or lifecycle exclusion that also preserves update
and rollback behavior. Those would be additional firmware changes, not free
placement. The inventory now reports the exclusion explicitly.

Next expansion leads are the smaller gaps below this scratch base (notably
`2000cb00..2000d000`, 1280 bytes, and `2000d480..2000d800`, 896 bytes), subject
to computed descriptor/DMA and alias audits. There is also 896 bytes between
the last mapped audio descriptor and the scratch base, `2000d880..2000dc00`,
which still requires classification. SPIFI remains the separate larger-code
alternative. None of these leads is authorized for installation yet.

Read-only Ghidra exports are `usb-sram-stream-*`, `usb-sram-concrete-read*`,
`usb-sram-ring-read-raw.txt`, `usb-sram-update-stream-callers.txt` and
`usb-sram-usb-stream-object-raw.txt` in the Phase 6 evidence directory.
Ten targeted tests pass, including byte-for-byte verification of seven raw
exports against the pinned stock image, exact vtable/reader instructions and
a conditional arithmetic model. No device access, packaging or installation
occurred. Phase 6 and the overall phases 3--10 goal remain incomplete.

## Further SRAM expansion: USB/ETB bank audit (2026-08-31)

User requested expansion rather than more code shrinking. No existing linker
ceiling, device state or firmware artifact was changed in this investigation.

NXP UM10430 sections 2.2 and 10.4.8 establish that the separate 16 KiB
`2000c000..20010000` bank can serve as ordinary AHB SRAM when ETBCFG
(`40043128`) bit 0 is one. ETB mode instead reserves the entire bank.
This is a real physical-memory lead, not the unimplemented `20004000..2000c000`
hole. Source: https://community.nxp.com/pwmxy87654/attachments/pwmxy87654/lpc/34386/1/UM10430.pdf

New `tools/inventory_usb_sram.py` hash-pins image 0 and checks raw constructor
evidence. Subtracting only the four previously mapped USB descriptor regions
produces these **geometric gaps, not free allocations**:

| Range (half-open) | Bytes | Literal candidates |
| --- | ---: | ---: |
| 2000c000..2000c800 | 2048 | 12 |
| 2000cb00..2000d000 | 1280 | 0 |
| 2000d180..2000d400 | 640 | 16 |
| 2000d480..2000d800 | 896 | 0 |
| 2000d880..20010000 | 10112 | 125 |

Read-only Ghidra classification of all 125 upper-gap literal candidates found
117 fully covered by existing instructions and eight with undecoded bytes.
Crucially, two are real literal loads: `10084cec` and `10084ee4` hold
`2000dc00`, read at `10084c1a` and `10084eae`. Raw caller instructions show
each passing that destination and a received word count shifted left by two
to `100845d0` (`10084c22`, `10084eb6`). The allocation's upper bound is not
established. Consequently **the 10112-byte gap cannot be claimed free**;
even the attractive aligned `2000e000..20010000` tail requires tracing this
buffer's maximum extent first. Instruction overlap is not a complete absence
proof for other references either.

Evidence: `usb-sram-upper-tail-classification.txt` and
`usb-sram-dc00-users.txt` under `evidence/derived/firmware/phase6/`.
The inventory explicitly reports this unresolved stock buffer separately
from the descriptor geometry and never authorizes placement.

Next: resolve `100845d0` and its caller's protocol length limits; classify
the other undecoded candidates; audit computed/DMA/bit-band access and ETB
configuration. Only then choose a bounded region and test loader delivery
offline. If this bank is unavailable, SPIFI/U6 remains the larger-code path,
but needs its own programming/recovery mechanism; the SD card's capacity
does not create directly executable CPU SRAM. An SD-loaded overlay would
still need a reserved SRAM execution window and safe replacement scheduling.

Seven targeted inventory/USB/audio regression tests pass. No USB access,
flash, firmware installation or runtime free-memory claim was made.

## Commanded flush task adapter isolated fit (2026-08-31)

The admitted flush probe occupies 398 code bytes at 20003d74..20003f02,
then two alignment bytes and 28 zero state bytes at 20003f04..20003f20.
Projected remaining AHB capacity is **224 bytes**. Actual combined completion
build remains unchanged with 652 AHB bytes; this probe is not appended yet.
Its C frame is 24 bytes, alignment entry 8/12, with stock sleep's frame
additional. These are partial costs, not a whole-task bound.

Seven targeted tests pass, including deterministic ARM builds and bounds.
No initialization/hook or firmware installation occurred. Future submission
binding, completion-bit processing and control-flow hooks are not included
in the projected remaining-space figure.

## Unified event router fit (2026-08-31)

The completion variant appends 16 bytes at 20003d64..20003d74 for the
single-target EP0 event router, with a two-byte preceding alignment gap.
Remaining AHB capacity is **652 bytes**; second-bank capacity remains 274.
No stack is allocated by this tail router and no argument register is changed.
Six targeted tests pass; all preceding binary sections are unchanged.
`event-router.bin` SHA-256:
`26d295410dce4300f9ae8d0b27df8309807ffe2546548d88bf15c7e2d8f7febb`.
Callback registrations remain stock; no packaging or installation occurred.

## Completion ingress appended in AHB (2026-08-31)

The `--with-completion` variant appends 142 bytes of completion ingress at
20003cd4..20003d62, including its alignment wrapper and cross-bank publication
veneer. Remaining AHB space is **670 bytes**; second-code-bank space remains
274 bytes. Previous binary sections are unchanged. The shared event signal
function is exposed by a zero-code Thumb alias, not duplicated. The C frame
is 16 bytes, excluding its callers and callees.

Five targeted tests pass, including deterministic combined builds, baseline
preservation and instruction/call-target checks. New `completion-ingress.bin`
is an extraction artifact only; no packager, callback registration or live
installation was performed. The remaining byte budget excludes future hook
and lifecycle integration code.

## Completion code placed in second local-SRAM bank (2026-08-31)

`build_ahb_state_probe.sh --with-completion` extends the submission variant
without changing any earlier extracted binary. Completion code occupies
10089c84..10089eee (618 bytes), after the existing reader code, leaving
**274 bytes** before 1008a000. Its eight zero state bytes occupy
20003ccc..20003cd4, leaving **812 AHB bytes**. This avoids the earlier
all-AHB projection's 192-byte margin without shrinking the implementation.

Four targeted tests pass. Repeated builds are identical; split-bank code
equals the isolated implementation with only its binding-state address
literals relocated. Existing event/submission references stay unchanged.
Linker assertions enforce both bank ceilings; no unresolved symbols or
relocations remain. Completion-code SHA-256:
`6ad80a7aefdf7a67239c8ef26135e8cf75f3ea7d3a81ac085d20f609807e4643`.

This is a combined offline link, not a delivered firmware image. Future
packaging must include `completion-code.bin` and `completion-state.bin`, and
future callers crossing banks may require veneers not included in these
remaining-space figures. No new stock hook, runtime ownership proof or live
installation was performed.

## Completion binding ARM fit exposes tight remaining margin (2026-08-31)

The isolated completion publication/resolution/retirement probe occupies
618 bytes at 20003ccc..20003f36. After two alignment bytes its eight-byte
binding state occupies 20003f38..20003f40, leaving only **192 bytes** in this
projection. The actual `--with-submission` combined variant is unchanged and
still has 820 free bytes; completion is not combined-linked yet.

Repeated ARM builds are byte-identical with no unresolved symbols/relocations.
Tests also rebuild the preceding combined variant and verify that the probe's
external state aliases match the actual event and submission objects, not
just arbitrary fixed addresses. Compiler frames: publish 24, resolve entry 0,
resolve helper 24, retire 32, events-valid 0, submission-valid 8 bytes. Called
helper frames must be included in a whole-path audit; these are not final
stack bounds.

This projected margin does not establish fit for remaining task/IRQ admission,
PRIME hooks, wake coupling or controller-lifecycle checks. The next placement
decision must account for those components and the remaining other-bank space;
do not treat this isolated fit as a complete firmware allocation. No flash
artifact was packaged or installed.

## Submission components in combined offline variant (2026-08-31)

`build_ahb_state_probe.sh --with-submission` now extends the event-pump
variant with `.submission_code` at 20003aa8..20003cac (516 bytes) and
`.submission_state` at 20003cac..20003ccc (32 zero bytes). Remaining AHB
capacity in this variant is **820 bytes**, matching the isolated projection.
Every earlier extracted binary section is unchanged. The submission epoch
alias is bound beside the actual epoch object at 200023e8, not separately
initialized state.

Four targeted tests pass: repeated deterministic combined builds, complete
baseline binary preservation, exact isolated-code equality, section/state
bounds, symbol/relocation checks, ARM fit and native ownership/observer tests.
The new `submission-code.bin` and `submission-state.bin` artifacts must be
delivered explicitly by a future packager; none was changed or run here.
No task/IRQ admission wrapper or new stock hook is included. Linking alone
does not establish runtime SRAM ownership or close the installation gate.

## Submission and observer ARM fit (2026-08-31)

An isolated ARM link of the submission tracker plus bounded observer occupies
516 code bytes at 20003aa8..20003cac and 32 explicitly initialized zero state
bytes at 20003cac..20003ccc. That leaves **820 bytes** before 20004000 if
these sections are subsequently appended to the current event build. They
are not yet part of that combined build, whose actual free space remains
1368 bytes. No admission/alignment wrappers or new hook veneers are included
in this isolated cost.

Repeated builds are byte-identical, with no unresolved symbols or relocations.
Compiler frames: reserve/arm/release 24 bytes each, complete 16, observer 20,
shared validity helper 16. Observer has no calls or explicit store instructions;
its compiler prologue still uses stack. Calls to validity add its frame to
the caller's frame; none of these figures is a whole-task stack bound.
The linker pins the existing epoch address 200023e8 and asserts the AHB ceiling.

The probe requires caller-owned exclusion, valid private pointers and proven
quiescence input. Its direct volatile read callback provides DMB barriers but
does not recover bus faults. These are unhooked internal functions, not safe
USB-callable entry points. No combined packaging or live installation occurred.

## Claim-preservation correction and current layout (2026-08-31)

Moving output clearing to the EMPTY-only pump path reduces `.event_code`
from 688 to 684 bytes at 200035a0..2000384c. The current following sections:

- `.events_state`: 2000384c..200038c8, 124 bytes.
- `.event_ingress`: 200038c8..20003914, 76 bytes.
- `.event_task`: 20003914..200039ac, 152 bytes.
- `.event_frame`: 200039ac..200039ca, 30 bytes.
- `.event_retire`: 200039cc..20003aa8, 220 bytes (two-byte alignment gap).

Remaining AHB space is **1368 bytes**. Earlier near/second/state/AHB-code/
cancellation sections retain their bytes. Absolute state references and
relative branch targets in the moved code are checked by the combined tests;
isolated and combined pump binaries agree. Four targeted tests pass. No
installation or live-memory ownership proof is implied by this layout.

## Exact-claim retirement linked (2026-08-31)

The event-pump variant adds `.event_retire` at 200039d0..20003aac,
220 bytes including the 20-byte alignment entry. The preceding frame section
ends at 200039ce, so two alignment bytes are also consumed. Remaining AHB
capacity is **1364 bytes**. Earlier sections and initial-state bytes are
unchanged. The retirement C frame is 20 bytes and its entry adds 8/12; it has
no callees. This is not a whole-task stack bound.

Extracted `event-retire.bin` SHA-256:
`976fa7d9d82116bf0070a5cbd15dcf7cc80520b895c66960fc3018bfe2c1bef3`.
Seven targeted tests pass, including repeated combined builds and exact
earlier-section preservation. The adapter remains unhooked and must not be
called without the private task-frame reservation. No packaging or live
installation was performed.

## Boot epoch correction costs no additional memory (2026-08-31)

The event-pump candidate now reserves epoch one for boot notifications while
rejecting it as SETUP authority. This changes one initialized state byte and
four code bytes; all section sizes and addresses stay fixed. Remaining AHB
space is still **1586 bytes**. Other build variants remain byte-identical.
The event candidate's new original-state SHA-256 is
`5c67179457a8ec38898029186216735b8b2f65b4c8aaa732bb260e13f27f43b9`;
AHB code SHA-256 is
`fae13c33c3135f57625bc8a83be8e4f0cade82cf359349fb7f318166666c6a53`.
Five targeted tests pass; see PHASE6-READER-WIRE.md for lifecycle semantics.
No packaging, initialization on live hardware, or installation occurred.

## Private event-frame entry candidate (2026-08-31)

The event-pump variant appends `.event_frame` at 200039b0..200039ce,
30 bytes including the linker-generated stock-task veneer. Previous sections
are unchanged; **1586 bytes remain** before 20004000. The new extracted
`event-frame.bin` has SHA-256
`029a3286bd94c5ac559d25916c1d047e3bf5cd69f36fd484cea5fecdcf6e0a50`.

The unhooked entry reserves 16 persistent stack bytes before calling the
stock task: 12 for a future private event record and four for saved LR.
This is stack cost in addition to the 30 code bytes, not additional AHB state.
It retains the stock task's local offsets and original entry alignment.
Ten targeted tests pass, including deterministic combined builds, byte-level
entry/return/veneer checks and stock-backed stack interval checks. No loader,
constructor pointer or live device was modified. Whole-task stack bounds and
the combined producer/claim/tail lifecycle remain open.

## Task-side event adapter linked (2026-08-31)

The event-pump variant now appends `.event_task` at
20003918..200039b0: 152 bytes, including its 20-byte alignment entry.
Earlier sections remain unchanged. The candidate AHB allocation therefore
has **1616 bytes remaining** before 20004000. Near and second-region payloads
remain 3066 and 852 bytes respectively. The adapter's C frame is zero;
the alignment entry adds 8/12 bytes, not a whole-call-chain stack bound.

Five targeted tests pass across combined-build, USB-stack and event-pump
tests. `event-task.bin` is a separate extracted artifact; a future packager
must deliver it along with the other sections. No task hook, callback
registration, packaging or installation was performed. This establishes
offline fit and instruction checks, not live SRAM ownership or safe activation.

## Stock-signature event ingress linked (2026-08-31)

The event-pump variant now appends 76 bytes at 200038cc..20003918 for an
aligned stock-signature ingress adapter. Previous sections remain unchanged;
**1768 bytes** of AHB remain. The C adapter uses no frame; its alignment entry
adds 8/12 bytes. Epoch storage is bound by a linker symbol placed immediately
before `.setup_epoch`, and tests verify it equals the actual epoch object's
address, 200023e8. Four targeted tests pass. No callback registration or
installation was performed; this is linked integration code only.

## Event pump in combined offline ELF (2026-08-31)

`--with-event-pump` now extends the cancellation variant without changing any
previous extracted binary section or hook. Separate `.event_code` occupies
200035a0..20003850 (688 bytes), identical to the isolated probe; explicit zero
`.events_state` occupies 20003850..200038cc (124 bytes). Actual remaining AHB
capacity is **1844 bytes**. Near/second/original-state/AHB-code/cancel-state
sizes remain 3066/852/852/4490/20 bytes.

Four targeted tests pass, including repeated combined builds, byte-for-byte
baseline preservation, standalone equality, section bounds, zero-state
initialization and native pump behavior. There are no unresolved symbols or
relocations. `event-code.bin` and `events-state.bin` are separate extraction
artifacts that a future packager must explicitly deliver; no packager was
changed or run. This closes combined-fit uncertainty, not execution ownership,
task/IRQ integration or live validation. No device traffic or installation.

## Priority/fault-mask sleep admission (2026-08-31)

The cancellation adapter additionally rejects nonzero BASEPRI or FAULTMASK
without changing either mask or touching task-owned state. Isolated code grows
12 bytes to 398; combined AHB code is 4490 bytes, ending 2000358a. Cancellation
state is now 2000358c..200035a0, leaving **2656 bytes**. Earlier sections and
the 24-byte C frame are unchanged. Five targeted tests pass; no installation.
See PHASE6-READER-WIRE.md for architectural evidence and remaining limits.

## Cancellation task admission enforced (2026-08-31)

The concrete cancellation adapter now rejects handler mode, unprivileged
thread mode and null epoch pointers before entering its guard or touching
task-owned state. Under the guard it requires current task index at 10007744
to be below 16 and equal the registered USB task ID at 10004b5c before reading
the epoch or USB registers. Invalid task identity fails the attempt.

This adds 48 bytes: isolated adapter is 386 bytes; combined AHB code is 4478
bytes ending at 2000357e. The zero-initialized 20-byte cancellation reservation
moves to 20003580..20003594, leaving **2668 bytes**. Near/second/original-state
and pre-cancellation AHB code bytes stay unchanged. C frame remains 24 bytes;
the reviewed C/stock/entry subtotal remains 52, not a whole-task stack bound.
Six targeted tests pass, including deterministic standalone/combined builds,
raw admission/guard/sleep instruction pins and stock task-registration checks.
Nothing installed; event handoff and lifecycle integration remain open.

## Combined cancellation variant (2026-08-31)

`--with-cancel-task` extends the connected-reader offline ELF: near/second/
original-state sizes stay 3066/852/852 bytes, AHB code grows from 4092 to
4430 bytes at 20002400..2000354e, and a separate 20-byte PROGBITS cancellation
state occupies 20003550..20003564. Remaining AHB capacity is **2716 bytes**.
The state is explicitly all zero (invalid timeout, no initialized attempt).
It is reserved only: no task begins or calls cancellation yet.

The previous 4092 AHB code bytes and all previous extracted binary sections
are unchanged; the appended 338 bytes exactly match the standalone ARM probe.
Six targeted tests pass, including repeated builds, state initialization,
symbol/section bounds, existing connected/observer variants and native task
ordering. AHB code SHA-256:
`59d32c0c8a2d51a429b48ab2460abd0cc49653c197285d6c107d63c004b058dc`.
The new 20-byte state SHA-256:
`de47c9b27eb8d300dbb5f2c353e632c393262cf06340c4fa7f1b40c4cbd36f90`.

This is actual combined linker fit, not loader delivery or live ownership
proof. The separate `cancel-state.bin` must be accounted for by any future
packager; none was changed or run. No device traffic or installation occurred.
USB task interception, generation/descriptor lifecycle and full stack/liveness
checks still gate Phase 6.

## Separate offline connected-reader variant

`--with-vendor-hook` connects the lower stock request hook to the aligned AHB
reader, with explicit claimed rejection and legacy-only unowned fallback.
Near/second/state/AHB sizes are 3066/852/852/4092; 234 near and 3076 AHB bytes
remain. Existing observer/session variants are unchanged. Combined forwarding
wrappers use at most 36 stack bytes, giving a still-partial 472-byte budget
with reviewed caller/C/context costs. Five targeted tests pass. No install;
see PHASE6-READER-WIRE.md for evidence and remaining lifecycle/live gates.

## Observer/reset alignment wrappers fit

Current expanded build: near 3034 (266 free), second 852, state 852, AHB code
4052 at 20002400..200033d4 (3116 free). Two new 20-byte AHB wrappers align
IRQ-hook C calls; extra veneer costs eight net near bytes. Known observer/reset
chains become 44/60 stack bytes excluding stock ISR/exception frames. 660
targeted cases pass; no installation. See PHASE6-READER-WIRE.md for exact
hashes, preserved guards, historical-variant scope and remaining gates.

## SETUP-copy alignment wrapper in AHB

Observer AHB code is 4012 bytes, ending 200033ac (3156 free). Near/second/
state remain 3026/852/852; only the near copy veneer target changes. The new
20-byte wrapper plus two padding bytes aligns the existing SETUP-copy C call
and restores exact stock SP, adding at most 12 transient stack bytes on that
separate path. 645 targeted cases pass, primarily alignment models. Offline
only; other C-entry alignment and live gates remain. See PHASE6-READER-WIRE.md.

## Aligned callback entry fits in AHB

Observer AHB code is 3990 bytes at 20002400..20003396 (3178 free).
Near/second/state stay 3026/852/852. New six-argument wrapper consumes
38 code bytes plus two alignment bytes and at most 20 stack bytes. Known
new-code subtotal including it is 268; adding reviewed caller/context costs
gives 456 bytes of the nominal 768, not yet a full live safety bound.
389 targeted cases pass, predominantly argument/alignment models. No installed
hook targets the wrapper; no device changes. See PHASE6-READER-WIRE.md.

## EXECUTE scheduler preflight included offline

Observer AHB code is now 3950 bytes at 20002400..2000336e, leaving 3218
bytes. Near/second/state remain 3026/852/852 bytes. The adapter validates the
fixed stock task list for phase-2 EXECUTE before ring publication, retaining
its outer interrupt mask through downstream dispatch/kick. The new scan has
at most 16 next-pointer reads plus one head read. No extra persistent state.

Vendor frame grows 72 to 88 bytes; the partial stack audit now reports 248
known bytes on the preparation chain, or 220 on the snapshot chain. Neither
includes full stock/upstream/exception cost. Nine targeted tests pass, including
deterministic builds and unchanged session-core behavior. Still offline only;
SRAM ownership, descriptor lifetime, complete scheduling integrity/timing and
live validation remain unresolved. See PHASE6-READER-WIRE.md.

## Stock-ABI admission adapter linked offline

Current observer variant: near/second/state/AHB-code = 3026/852/852/3826
bytes. AHB code ends at 200032f2, leaving 3342 bytes. Added callback admission
uses private OUT snapshot and guarded real dispatch; no extra near code or
persistent state. Ten targeted tests pass. Stock disassembly confirms the
phase-2 adapter restores the OUT pointer before calling the client, but its
length is copied from wLength and is not received-length evidence.

The new wrapper adds a 72-byte stack frame including its private buffer.
Sampling chain is 204 bytes (72+112+20), excluding upstream/exception frames.
Compiler sharing changes guarded-dispatch frame from 32 to 40 bytes and adds
a 16-byte capture-check helper on that branch. Historical stack totals must
not be reused for this variant. Full backend-chain/latency analysis remains.
The candidate is not hooked into the installed callback or flashed; phase 6
is incomplete. See PHASE6-READER-WIRE.md for exact evidence and open gates.

## Fixed-address sampler and private OUT snapshot included

The offline observer variant now links the concrete USB sampler and bounded
private-copy routine in AHB SRAM. Near/second/state/AHB-code sizes are
3026/852/852/3558 bytes. AHB code spans 20002400..200031e6, leaving 3610
bytes before 20004000; near and second code still have 274 and 892 bytes
respectively. This adds 432 AHB code bytes without consuming more near code
or persistent state. Eight targeted tests pass, including two deterministic
combined builds and unchanged session-core regression.

Sampler validates three stock layout pointers before reading the fixed dTD;
the private copy samples completion on both sides under a saved PRIMASK guard.
Its known added call-chain stack is 132 bytes (112 snapshot + 20 sampler),
excluding caller, private output storage and exception frames. Hardware DMA
continues despite PRIMASK: equal samples are not lifetime/ABA proof.
Stock callback integration, descriptor lifecycle, full stack/timing analysis,
loader delivery and live ownership/execution remain unproven. Nothing flashed.
See PHASE6-READER-WIRE.md for build evidence.

## Guarded captured dispatch included

The observer build now links captured-state validation to the real reader
router. Near/second/state/AHB-code are 3026/852/852/3126 bytes, leaving 274
near and 4042 AHB bytes. It adds a 32-byte stack frame, making the known
preparation chain 152 bytes excluding upstream/exception frames. Five targeted
tests pass. Stock vendor-callback hookup and full timing/hardware gates remain
open; see PHASE6-READER-WIRE.md. Nothing was installed.

## Stock setup-copy capture included

Observer variant now links the stock-copy wrapper and its initialized
12-byte capture. Near/second/state/AHB-code are 3026/852/852/2994 bytes;
274 near bytes and 4174 AHB bytes remain. Copy wrapper frame is 32 bytes
excluding stock/upstream calls. Five targeted tests pass. Hardware capture
ordering, reader admission, loader and live validation remain incomplete;
see PHASE6-READER-WIRE.md. Nothing was installed.

## Compound reset guard cost

The combined observer variant now holds one interrupt guard across generation
and session invalidation. Near code is 3010 bytes (290 free); second/state/AHB
remain 852/840/2840 (4328 AHB bytes free). The reset chain's known added stack
cost is 48 bytes, not the historical 40. Four targeted tests pass. See
PHASE6-READER-WIRE.md for exact bounds and unresolved hardware validation.

## Combined observer with bus-reset invalidation

The observer variant now advances transfer generation from the USB reset
wrapper before session revocation. Near code grows four bytes to 2990
(310 free); second/state/AHB-code remain 852/840/2840 (4328 AHB code bytes
free). Shared veneer relocation changes section hashes without adding stack
depth. Five targeted tests pass; details are in PHASE6-READER-WIRE.md.
This remains an offline build, not an installed or live-validated firmware.

## Combined SETUP observer variant

`--with-setup-observer` adds the real observer hook/helper to the existing
session-core layout. Near code is 2986 bytes (314 free), second code 852
(892 free), AHB state 840, AHB code 2840 (4328 free). Epoch state is four
explicit zero bytes at 200023e8 in the loadable PROGBITS state section;
AHB code still starts at 20002400, ending at 20002f18. Six targeted tests
pass, including unchanged historical variants. This is an offline ELF/section
build, not packaged firmware or proof of boot-time initialization on the TT.
See PHASE6-READER-WIRE.md for exact hashes and remaining integration gates.

## Timed cancellation adapters included in ARM layout

Current session-core AHB code is 2806 bytes at 20002400..20002ef6,
leaving 4362 bytes before 20004000. This adds 136 bytes including alignment
to the previous router build. Near/second/state remain 2944/852/836 bytes.
The adapters accept caller-owned 20-byte timed cancellation state; that state
has not been allocated in persistent AHB state yet. Both adapter stack frames
are 16 bytes. They are linked for fit/control-flow review only, not invoked
by the stock hook or router. Six targeted regressions pass, including repeated
deterministic builds and unchanged older placement variants.

See PHASE6-READER-WIRE.md for exact build hash, compiler control-flow evidence
and the remaining hardware/loader/ownership gates. No installation occurred.

## Guarded command router now fits in AHB (offline)

The session-core build now includes the actual six-backend command router,
not only mock callbacks. Current sizes supersede the historical entries below:
near code 2944 bytes (356 free), second-bank code 852 (892 free), AHB state
836, and AHB code 2670 at 20002400..20002e6e (4498 bytes free to 20004000).
This adds 384 code bytes without increasing either local-SRAM code region
or persistent state. The linker supplies the cross-bank kick veneer.

This demonstrates expansion room without further compression, not safe live
ownership/execution of AHB or successful TT loader delivery. The stock EP0
hook is not connected to this router. See PHASE6-READER-WIRE.md for stack,
transfer-lifecycle and installation limits. No firmware was installed.

## Pre-OPEN enumeration correction

The guarded revoker now preserves an untouched UNBOUND/IDLE reader across
enumeration resets. AHB code is 2286 bytes at 20002400..20002cee (4882 free);
near/second/state remain 2944/852/836. Revoker stack is now 16 bytes, making
the USB reset wrapper chain 40 bytes before stock reset, rather than 32.
See `PHASE6-READER-WIRE.md` for the exact pristine-state predicate and limits.

## USB reset interception included offline

Session-core now includes a 16-byte near-SRAM bus-reset wrapper. Near code
is 2944 bytes (356 free), second code 852, AHB state 836, AHB code 2270
(4898 AHB bytes remain). The wrapper/revoker adds 32 known stack bytes before
returning to stock reset code. Five targeted regressions pass; details and
remaining lifecycle/live gates are in `PHASE6-READER-WIRE.md`. Not installed.

## Guarded response adapters included offline

Session-core AHB code now includes coherent receipt/result encoders: 2270
bytes at 20002400..20002cde, leaving 4898 bytes. Near/second/state are unchanged
at 2928/852/836. New adapter stack frames are 40/48 bytes. Five targeted
tests pass; `PHASE6-READER-WIRE.md` records exact evidence and limitations.
No candidate was packaged or installed.

## Session-gated execution included offline

The session-core ARM submit/kick path now requires the cookie/ID envelope.
AHB code grows to 1866 bytes, ending at 20002b4a with 5302 bytes remaining;
near/second/state remain 2928/852/836. Shared cookie matching introduces a
16-byte nested frame: preparation has 88 known stack bytes including it,
and kick/submit/match has 72, excluding external callers/exceptions. Five
targeted tests pass. Full stock scheduling stack and live memory gates remain;
see `PHASE6-READER-WIRE.md`. No installation occurred.

## Guarded session variant fits offline

`--with-session-core` now links the guarded session/preparation core. Near and
second-bank code remain 2928/852 bytes; AHB state increases to 836 bytes and
AHB code to 1806 bytes at 20002400..20002b0e, leaving 5362 AHB bytes. This
includes strict-alignment compilation of the wire/policy objects. Four targeted
session/layout regressions pass. See `PHASE6-READER-WIRE.md` for evidence,
stack costs and unresolved integration/live gates. Nothing was installed.

## Eight secondary alias candidates decoded

Read-only Thumb decoding resolves the representation of the eight previously
undecoded SPIFI candidates. Seven begin with a 16-bit unconditional branch;
14010fca begins with BLT. Each is immediately followed by **MOVS r2,#4**
(bytes 04 22). Pairing the branch halfword with that next instruction creates
the apparent 2204xxxx alias value. The branch destinations are 14010e56,
14011016, 14011090 and 14011096, all in the secondary code region, not AHB.

The pinned regression independently decodes the signed imm8/imm11 branch
displacements from stock bytes and checks the Ghidra instruction exports.
Evidence: `ahb-bitband-secondary-sites.txt`, `ahb-bitband-secondary-raw.txt`,
and their `decode`/`following` companions under Phase 6. These disassembly
entry points were explicitly supplied for inspection. Automatically created
function names/argument guesses are not treated as recovered ABI facts.

All 96 literal candidates now have an instruction-overlap explanation; none
has been established as an actual alias pointer. This exhausts this particular
literal inventory, **not** computed aliases, code-as-data reads, runtime
ownership or MPU permission. No actual reachability claim follows from forced
decoding alone. No device access, firmware packaging or installation occurred.

## AHB bit-band alias ownership scan

The ordinary 2000xxxx literal scans do not cover alternate bit-band addresses.
NXP UM10430 section 2.3.2 documents the AHB bit-band region and 22000000
alias base. The candidate tail 200020a4..20004000 maps to the half-open
alias interval **22041480..22080000** (32 alias bytes per target byte).
This is an access route to existing RAM, not additional storage capacity.

`tools/scan_ahb_bitband.py` pins stock image 0 and scans every byte alignment
within each separate primary/secondary payload, including the one-past-end
alias constant. It finds **96 candidates**, of which **24** have word-aligned
alias values. Read-only Ghidra classification records instruction overlap at
88 sites; eight secondary/SPIFI sites remain undecoded in the current project:
14010e98, 14010ecc, 14010f04, 14010f32, 14010f66, 14010f94, 14010fca, 14011000.
Recorded references to candidate bytes are only calls/jumps, not data reads.
See `evidence/derived/firmware/phase6/ahb-bitband-literal-sites.txt`.

No candidate is yet established as an actual alias pointer. Instruction
overlap does not exclude code-as-data reads, and an unaligned candidate may
still be part of pointer arithmetic. Computed aliases are not detected by
this scan. Follow the eight undecoded sites before treating this literal
inventory as exhausted; no whole-bank ownership or MPU gate has passed.
Tests cover alias geometry, bit mapping, source alignments, payload boundaries,
image pinning and correspondence between candidate bytes and Ghidra export.
No live reads, alias accesses, firmware packaging or device writes occurred.

## Experimental combined AHB-code placement

`bash tools/build_ahb_state_probe.sh --with-ahb-code` is an explicitly offline
variant. It moves the existing policy prepare/revoke/submit object and the
four wire adapters into AHB, while retaining interception hooks in local SRAM.
It uses a separate linker script; earlier variants retain their layouts.

| Section | Start | Bytes | Remaining to bank end |
| --- | --- | ---: | ---: |
| Near code (including veneers) | 1001731c | 2928 | 372 |
| Second-bank code | 10089930 | 852 | 892 |
| AHB initialized state | 200020a4 | 816 | — |
| AHB code (after 12-byte alignment gap) | 200023e0 | 1372 | 5828 |

The linker supplies two ten-byte long-call veneers in near SRAM at 10017e78
and 10017e82. They load the full odd Thumb addresses 2000258d (submit) and
2000253d (revoke) into r12 with MOVW/MOVT and branch with BX. They do not
change LR or SP. Near submit/kick and second-bank close/model interception
call these veneers, avoiding out-of-range direct BLs. Added near usage is
22 bytes including alignment. State contents remain identical to the prior
816-byte initialized block. AHB code includes all 492 wire-adapter bytes.

This proves combined **linkability and physical address fit**, not runtime
execution. No packaging/loader descriptor extension or installation occurs.
AHB runtime ownership, effective MPU execution permissions, actual TT loader
delivery, full stack budgets and lifecycle/USB dispatch integration remain
gates. The linker deliberately models executable AHB for this experiment;
its AX section flag is not evidence that the device permits execution there.

`tests/test_ahb_code_placement.py` rebuilds twice and checks identical sections,
boundaries, exact veneer instructions, all four incoming veneer call sites,
relocated entry addresses and absence of undefined symbols/relocations.
Example artifact: `/tmp/tt-ahb-state-probe.LTyWmY`; AHB code SHA-256
`ac675a625474dce9cc4a5159f2f983bf592d4cd9a3202b2b33d32751bcbe8ad3`.

## Wire adapters exceed remaining local-code budget

Standalone Cortex-M3 builds of status, preparation, result and receipt wire
adapters total **492 bytes**, versus **406** aggregate bytes left in the
current near/second-bank layout. Thus these functions cannot simply be
appended as built: they exceed that budget by 86 bytes even before dispatch.
They have not been combined-linked or installed. See `PHASE6-READER-WIRE.md`
for reproducible costs and exclusions. This strengthens the case for proving
additional placement capacity; it does not authorize AHB execution.

## Consolidated expansion budget (offline rebuild, 2026-08-30)

Rebuilt `--with-reply-hook` without changing or installing firmware. The
three section hashes match the idempotency-journal build documented below.
These are candidate layout budgets, not a measurement of installed free RAM.

| Candidate region (half-open) | Capacity | Linked use | Remaining |
| --- | ---: | ---: | ---: |
| Near local SRAM, 1001731c..10018000 | 3300 | 2906 | 394 |
| Second local SRAM, 10089930..1008a000 | 1744 | 1732 | 12 |
| AHB SRAM tail, 200020a4..20004000 | 8028 | 816 | 7212 |

The largest remaining lead is therefore the AHB tail, not further shrinking
the reader. Continue putting persistent state/buffers there in offline builds.
Using its remaining bytes for executable helpers additionally requires proof
of effective execute permissions, branch/call placement, runtime ownership,
and TT loader delivery. Data relocation already frees local executable space;
AHB code execution has not been established. Session/wire integration is not
included in these section sizes.

The 4 GB SD capacity does not enlarge executable SRAM. SPIFI/U6 is a separate
possible code-storage route, but SD slot writes do not establish that a changed
secondary object was installed there. Do not consume stack/guard space or
the unimplemented 20004000..2000c000 interval as expansion RAM.

## Idempotency journal linked

Serialized preparation now includes the full host-token journal. Second-bank
code is **1732 bytes** (12 free); near code **2906 bytes** (394 free); AHB state
**816 bytes**. Preparation's frame is 68 bytes. Future serializer/dispatch code
is not included in these totals. See `PHASE6-READER-WIRE.md` for exact evidence.

## Submit-and-kick wrapper uses near-bank space

The linked 68-byte orchestration wrapper brings near code to **2906 bytes**
(394 free). Second code/state remain **1636/800 bytes**. It schedules only
after publication and a second protected readiness check; it is still offline.
See `PHASE6-REPLY-INTERCEPTION.md` for call targets and unresolved gates.

## Result snapshot uses near-bank headroom

The 120-byte protected result adapter is now in the near bank, which uses
**2838 bytes** (462 free). Second-bank code remains **1636 bytes** (108 free),
AHB state **800 bytes**. The adapter has a 20-byte stack frame and no calls.
This uses existing split-bank capacity without further code compression;
see `PHASE6-REPLY-INTERCEPTION.md` for tests, hashes and remaining gates.

## Model-replacement invalidation hook included

The current serialized build includes revocation before model replacement,
filtered to the DSP context. Second-bank code is **1636 bytes** (108 free);
near code remains 2718 bytes (582 free), AHB state 800 bytes. Other lifetime
paths and installation/live gates remain; see `PHASE6-REPLY-INTERCEPTION.md`.

## Binding-clear invalidation hook included

The serialized build now includes instance-filtered revocation before the
stock proxy binding-clear operation. Code occupies **1604 bytes** in the
second tail (140 free), with near code and 800-byte AHB state unchanged.
The new hook/helper adds 32 stack bytes before exception stacking; stack
availability and other invalidation paths remain unproved. See
`PHASE6-REPLY-INTERCEPTION.md` for exact addresses and artifact evidence.

## Fixed transport submission included

The latest serialized submission takes no caller arguments: binding/state,
ring storage and prepared-frame addresses are internal. Code is **1570 bytes**
in the second tail (174 free), AHB state remains **800 bytes**, and near code
remains 2718 bytes (582 free). Submission's frame is 40 bytes. Readiness is
not connection-epoch proof; see `PHASE6-REPLY-INTERCEPTION.md` for details.

## Persistent owner-only request frame included

The latest serialized variant reserves 16 initialized AHB bytes for the
prepared request, removing caller-frame pointers from preparation/submission.
AHB use is now **800 bytes**, second-bank code **1578 bytes** (166 free),
and near code remains 2718 bytes (582 free). Details and artifact hashes are
in the newest section of `PHASE6-REPLY-INTERCEPTION.md`. This is still an
offline build, not an installed or end-to-end validated property reader.

## Serialized preparation transaction included

The latest `--with-reply-hook` replaces standalone encoding with atomic
policy selection, ID reservation and lifecycle preparation. Second-bank use
is **1574 bytes**, leaving **170**. Near code remains 2718 bytes (582 free)
and AHB state remains 784 bytes. Preparation's stack frame is 68 bytes;
caller/exception stack headroom is not yet proved. See the newest section of
`PHASE6-REPLY-INTERCEPTION.md` for evidence and outstanding integration work.

## Serialized policy adapters included

The latest `--with-reply-hook` variant also wraps encoding, revocation and
submission in the shared saved-PRIMASK exclusion, sampling stock ticks inside
submission. Second-bank use increases to **1458 bytes**, leaving **286**;
near code and AHB state remain unchanged. Details and remaining transaction,
lifetime and live-source gates are in `PHASE6-REPLY-INTERCEPTION.md`.

## Real receive hook now included offline

`--with-reply-hook` adds the actual clock-sampling, saved-PRIMASK helper and
assembly interception to the combined build. Second-bank use is 1390 bytes,
ending at `10089e9e` with **354 free**; near code remains 2718 bytes (582 free)
and state remains 784 bytes. Thirteen tests pass across clock pins, combined
hook, isolated hook, borrowed parser and all nine earlier layout variants.
See `PHASE6-REPLY-INTERCEPTION.md` for hashes, addresses and outstanding gates.
The helper/hook adds 64 stack bytes; this is not proof that the stock receive
task has sufficient spare stack. Nothing was packaged or installed.

## Borrowed reply adapter in combined offline layout

`--with-borrowed-reply` replaces the generic copied-snapshot router in the
ID-hook build with `tests/borrowed_reply_arm_probe.c`, using the bounded
16-byte record/four-byte scalar adapter. It does not add both parsers.
The actual ARM function is 192 bytes with a 36-byte static stack frame and
no calls; its two byte-copy loops are bounded by 16 and 4 respectively.
The wrapper deliberately takes `now` explicitly: clock provenance and
serialization are still caller obligations, not supplied by this probe.

The linked second-bank section is **1336 bytes**, ending at `10089e68`
with **408 bytes remaining**. Near code stays 2718 bytes (582 free), and
initialized AHB state stays 784 bytes. The ID trampoline moves to
`10089e40`; tests decode its patch target and stock resume after relinking.
Two builds produce identical sections, and the full nine-variant layout
suite plus borrowed/generic reply and assembly-hook tests pass: 12 tests.

Evidence build: `/tmp/tt-ahb-state-probe.Xs0d8V`; second-bank SHA-256
`3533f2ff7763a393266a3df5fad7a7d5ab61ae08a53e3862373539a5a17dc3e6`.
Reproduce with `bash tools/build_ahb_state_probe.sh --with-borrowed-reply`.
This still excludes the receive-interception assembly from the combined
layout. Its isolated address from earlier notes cannot be reused here:
it would overlap the relocated ID trampoline. The final linker must place
it, and supply the real clock/critical-section helper. No image was packaged,
no device was accessed, and no runtime ownership or installation gate passed.

## ID-candidate hook in combined offline layout

`--with-id-hook` extends the policy build with the real assembly candidate
step and its separately extracted ten-byte patch section. Second-bank code
is now **1324 bytes** at `10089930..10089e5c`, leaving **420 bytes**. The
hook occupies `10089e34..10089e5c`, including its context literal; near code
and 784-byte initialized AHB state are unchanged. This is still a synthetic
ELF, not an updated image or installed allocator.

Combined reader SHA-256:
`68961a0485ca1716ac591f1cadcf60e3999b3cd4d2286b9c2080df891c574a5a`.
Example temporary artifact: `/tmp/tt-ahb-state-probe.Z15lHi`.
The repeated-build test now covers eight variants, and additionally decodes
the ID patch target and the fragment's return to `10082292` from linked
bytes. The stock collision-loop instructions are not part of this patch.

The allocator's partition is not activated by this test. Clean initialization,
complete ID-producer coverage, DSP preservation of high-bit IDs and exclusive
reply routing remain required. Reply interception, outer serialization,
policy lifecycle hooks and the USB interface still need integrated code;
420 second-bank bytes plus 582 near bytes are remaining budgets, not proof
that the final adapter fits. No firmware packaging or device access occurred.

## Combined policy/submit/revocation ARM fit

`--with-policy` now links the bridge, lifecycle/reply helpers, admission
hooks and a concrete ARM policy encoder/revoker/submission adapter in one
offline ELF. This variant replaces the standalone ring probe with the ring
implementation inlined inside the submission adapter; it does not remove
ring validation or publication ordering. No production call site invokes it.

Second-bank code totals **1284 bytes**, ending at `10089e34`, with **460
bytes remaining**. Near code remains 2718 bytes with 582 free. Initialized
AHB state totals **784 bytes**, ending at `200023b4`. The full 16-entry policy
occupies 192 bytes at `200022f0`; count is at `200023b0`. Both are extracted
as zero-initialized PROGBITS, so the encoder denies every selector initially.
This is capacity for future verified bindings, not approval of any live entry.

Compiler-reported frames: encoder 32 bytes, revoke zero, submit 40, shared
local poll helper zero. Function sizes are 120, 64 and 388 bytes respectively;
the total also includes compiler helper/alignment effects. These frame sizes
exclude callers, interrupts and future outer-critical-section glue.

Reader SHA-256: `9255f4c5deacb5cc868a3a6bbc7f4761f979d99461a99b69fe0fecdf7302b0f9`.
State SHA-256: `e58acd4d71df6b2092feb1cd8b8e3c07bc61581eafed93a2c5a392cb426456df`.
Example temporary artifact: `/tmp/tt-ahb-state-probe.P4lGrJ`.

Repeated-build regression now covers seven variants, exact function/state
placement, initialization and per-function stack reports. The policy still
needs verified object bindings, teardown/rebuild hooks and serialized activation;
submission still needs the outer critical section, live connection truth,
global ID exclusion, post-publication kick, reply interception and USB API.
The remaining 460 bytes cannot be assumed sufficient for all that work.
No firmware image was packaged or installed and no device traffic occurred.

## Combined ARM ring-publication fit

The `--with-ring` offline variant extends the real bridge/reader/admission
build with `tests/frame_ring_arm_probe.c`. Its ring helper uses the same
admission state and an inlined ARM DMB publication barrier. Generated code
contains no calls to stock functions or indirect barrier callback. It does
not yet acquire a critical section or kick transmission; the function is
retained for inspection, not invoked by the monitor.

The helper is 228 bytes including its literal pool, with a compiler-reported
36-byte stack frame. Second-bank code now totals **908 bytes**, ending at
`10089cbc`, leaving **836 bytes**. Near code remains 2718 bytes (582 free),
and initialized AHB state remains 588 bytes. Thus actual combined linkage,
not isolated size addition, still fits. The global caller/interrupt stack
budget remains unproved; 36 bytes is not that total.

The raw sequence at function offset 196 is accounting store (+0x18), DMB,
then publication store (+0x1c), pinned by the repeated-build regression.
The inspected copy loop compares its index to 16 and masks destination
offsets to nine bits. These are compiler-output observations, not a live
memory-ordering or exclusion proof.

Combined reader code SHA-256:
`1029591d40d7fb4ed3189ee26e1b2e52516f9640ff533871e91bd00834b406df`.
State, near code, and original USB hook retain their prior hashes. Example
artifact: `/tmp/tt-ahb-state-probe.yZ4Kcj`. All six build variants are
rebuilt twice; tests check retained function/section placement, initialized
state, no unresolved relocations, exact code sizes and publication bytes.
The host ring-state regression remains separate from these ARM layout tests.

Next required integration is request validation/reservation, the complete
serialized admission-to-lifecycle transition and post-publication kick,
reply interception and USB request/status handling. No image packaging,
live memory access, or installation occurred.

## Combined bridge, reader and real admission-hook fit

`tools/build_ahb_state_probe.sh --with-admission` now links the actual
task-enabled bridge, all five lifecycle operations, reply router, three
whole-call wrappers, three displaced-prologue trampolines and real
instance/PRIMASK admission helpers in one offline ELF. No inert helper
stand-ins remain in this variant. The production builder/linker is unchanged.

| Region | Combined extent (half-open) | Bytes | Remaining tail |
| --- | --- | ---: | ---: |
| Near bridge code | 1001731c..10017dba | 2718 | 582 |
| Second-bank reader and admission code | 10089930..10089bd8 | 680 | 1064 |
| Initialized AHB state | 200020a4..200022f0 | 588 | 7440 |

State consists of the 548-byte bridge, 28-byte lifecycle at `200022c8`,
and 12-byte admission record at `200022e4`. The extracted PROGBITS data
contains `TTB3` followed by zeros. Each of the three new entry-branch
sections contains four bytes at its intended stock entry address; these
sections are extracted separately, not written into an image. The existing
USB hook and near-code bytes are unchanged from the state-only probe.

Combined reader code SHA-256:
`d5d5930e0848ed1cb08bfcfcd381e725c48fd4c56f67203c760116a438e83696`.
Combined state SHA-256:
`bbe52c03cc1687c6269bda88d333a1b44e62f66e70575be266fd7225e467ef0d`.
Example output: `/tmp/tt-ahb-state-probe.dGVhhE` (temporary artifact).

`tests/test_ahb_state_probe.py` builds all five variants twice and compares
code/state/hooks, verifies retained function placement and exact data
initialization, and checks absent unresolved relocations. All five pass.
The isolated trampoline tests separately decode entry/resume/helper targets;
the combined test currently checks placement/presence and repeatability,
not CPU execution of those paths.

This removes the need to estimate combined size from independent objects.
It does not finish reader integration: ID allocator hooks, pre-completion
reply interception, bounded custom frame publication, USB request/status
glue, teardown invalidation and the live gates remain. Memory ownership,
loader delivery, hook coverage/return classification and aggregate stack
must still be established before installation. No device operation occurred.

## Current follow-up: alternate banks (2026-08-30)

The failed noinline-put32 size experiment was reverted. The restored
task-enabled bridge rebuild passes both host suites and compares byte-for-byte
with `/tmp/tt-dsp-tx-verified-20260830/payload.bin` (3268 bytes, 32 bytes
headroom). Older sizes below describe earlier candidates.

Using local NXP `evidence/reference/nxp/UM10430.txt`, table 5 / Figure 3,
the **LPC1820** has 96 KiB local SRAM at 10000000, 40 KiB at 10080000,
16 KiB AHB SRAM at 20000000, and 16 KiB USB/ETB AHB SRAM at 2000c000.
The 20004000..2000c000 interval is not extra LPC1820 RAM. Do not use the
larger LPC1830/1850 bank sizes or count bit-band aliases as extra storage.

New `tools/scan_alternate_sram.py` pins the source image, verifies all three
load intervals, excludes descriptor boundaries, and scans every alignment
for candidate pointers (including one-past-end):

| Region, half-open | Physical bytes beyond loaded element | Literal candidates |
| --- | ---: | ---: |
| 10089930..1008a000 | 1744 | 0 |
| 200020a4..20004000 | 8028 (word-aligned start) | 22 |
| 2000c000..20010000 | Not free: USB/ETB bank | 177 |

The new **8028-byte AHB tail** is worth investigating alongside the smaller
local-bank tail. It is not declared unused. The corrected Ghidra reference
scan found zero recorded references into that AHB tail, but literal scanning
finds 22 candidates and neither scan excludes computed/runtime ownership.
Several candidates were checked in raw instructions: 1008668c's 20002500
is two MOVS instructions; 10088bd8's 20002100 is also instruction bytes;
10010b3e's 20004000 crosses an MMIO literal and a following MOVS. These are
not positive evidence of SRAM users. Remaining candidates and dynamic/DMA
allocations still need classification before placement.

Evidence: `alternate-sram-literal-candidates.json`,
`ahb-first-tail-references.txt`, `ahb-tail-candidate-sites.txt`,
`ahb-tail-data-candidate.txt`, `ahb-tail-io-candidate-sites.txt` under Phase 6.
Three tests check exact hardware ranges, image rejection, inventory bounds
and the distinction between instruction-byte candidates and real pointers.

### Computed AHB selector bounded in the inspected path

Raw `ahb-index-toggle-instructions.txt` identifies `1000f844` as the writer
of byte `100007d2`: increment, truncate to byte, compare against one, and
reset values above one to zero. Its published buffer at `10008838` is
`20000000 + index * 0x408`. Every possible incoming byte produces index
zero or one on this path, covering two slots in `20000000..20000810`.
That ends exactly at the separately identified audio-ring metadata.

`ahb-index-clear-instructions.txt` resolves the omitted third argument in
the decompile of `10010534`: R2 is `0x408` at the memset call at `10010576`.
This initialization path uses the index directly, without the toggle's
local clamp. Startup zeroing covers `100007d2`; the inspected base-alias
copy writes only `100007c0..100007d2` (exclusive), not the index byte.
These observations support the two-slot interpretation but do not prove
all indirect writers, initialization ordering, or subsequent packet-copy
lengths. In particular, a bounded selector is not a bound on a parser's
received payload length. Do not promote this to whole-bank non-use proof.

Evidence: `ahb-index-writer.txt`, `ahb-index-base-users.txt`, and the two
raw instruction exports above. The hash-pinned regression checks the exact
selector instructions, both literal sets, the clear length, and all 256
incoming index values. No device access or firmware installation occurred.

### Receive length defeats a selector-only placement proof

The next raw trace closes the destination chain: literal `100102e0` is
`10008838`, the published slot pointer. At `1001027e..100102a2` the parser
reads four header bytes, checks byte zero against `0xbf`, then requests
`header[2] * 256 + header[3] + 1` bytes into `slot + 4`. There is no
slot-capacity comparison between header receipt and this second call.
The header-derived request can be 1..65536 bytes; the nominal slot has
only `0x404` bytes after its four-byte header.

Wrapper `1000f950` forwards the length unchanged to `1000e09c`. Raw code
there copies bytes with a postincrementing destination (`1000e110`),
wrapping the SOURCE ring index only. Each iteration limits its chunk to
available input versus remaining request, then subtracts that chunk and
loops until the whole request is satisfied or an error occurs. Ring
capacity is therefore not a total destination-length bound. Validation
at `1000fb1c` follows receipt, too late to bound this copy.

This is a static missing-bound finding, not a demonstrated live overflow:
the upstream producer's legal packet lengths, reachable inputs, and error
behavior still matter. No malformed input was generated or sent. It does
mean the proof cannot claim the AHB tail is untouched simply because the
slot selector is zero/one. Follow the producer's length contract or establish
a checked receive bound before approving this bank. The second local SRAM
tail remains a separate placement candidate, not automatically approved.

Evidence: `ahb-packet-header-length.txt`, `ahb-packet-pointer-literal.txt`,
`ahb-receive-length-instructions.txt`, `ahb-serial-copy-instructions.txt`,
and `ahb-serial-receive-body.txt`. Tests pin the header-length expression,
destination increment, wrapper call, and remaining-length loop; their
arithmetic counterexample disproves a slot-capacity inference only.

### Normal iWRAP traffic has a separate, documented bound

The hardware map already connects this parser to the USART0 iWRAP MUX
transport; it is not an unidentified serial producer. Rechecked Silicon
Labs [UG217 section 7.75.3, table 10, printed page 166](https://www.silabs.com/documents/public/user-guides/UG217.pdf)
on 2026-08-30: the header contains six reserved flag bits required to be
zero and a ten-bit data length, with at most 1023 payload bytes. The guide
applies this frame format to both directions between host and module.

Under that explicit producer contract, the maximum write extent per slot
is four header bytes + 1023 payload bytes + one trailer = 1028 bytes,
leaving four bytes inside the 1032-byte slot. Thus compliant normal traffic
does not reach the AHB candidate through this receive path. Enumerating all
1024 legal lengths in the pinned placement test checks that arithmetic.
This is a conditional protocol bound, not evidence that the installed
module version enforces it in every circumstance. The missing defensive
flag/length check remains separately recorded; do not conflate corrupted
framing with normal ownership or require a malformed live test to proceed.

The next placement audit should now focus on remaining computed bank users,
while retaining this producer-contract assumption explicitly. No UART input,
Bluetooth commands, firmware updates, or device reads were performed.

### Reconstructed contiguous first-AHB layout

`tools/ahb_bank_layout.py` consolidates the independently traced extents:
two MUX slots, two ring-metadata records, two audio rings, two USB sample
arrays, two serial receive buffers, and the third loaded element. Their
ten extents tile `20000000..200020a3` without a gap or overlap. One alignment
byte separates that layout from the proposed `200020a4..20004000` extension.
This is stronger layout evidence than zero literal hits, but not proof of
the absence of another computed owner. The report deliberately keeps
`placement_authorized=false` and records conditions per object.

Next concrete unresolved owner check: the serial interrupt producers, since
the foreground consumer's ring wrap is verified but does not constrain a
separate ISR's writes. The iWRAP maximum-length contract resolves normal
receive-slot sizing; malformed framing remains a distinct stock weakness.
The targeted layout, serial, audio, alternate-bank and startup suites pass
11 tests. No extension was linked or installed.

### Serial interrupt producer bound verified

Literal `10016aa0` supplies the same driver-state array `10000384` as the
constructor and foreground consumer. The shared handler at `100169b0`
computes the next producer index from state `+0x10`, resets it to zero
when it reaches capacity `+4`, and compares against consumer `+0x14`.
When full, it skips the store and index publication. Otherwise it writes
one byte at `buffer + old_index` and publishes the wrapped next index.
The raw store is `10016a64`; publication is `10016a68`.

Starting from the constructor's zero index and intact positive capacities,
induction bounds every store to the configured ring. Regression checks
each index in capacities 0x800 and 0x100, including full/drop and store
outcomes. These rings end at `20001760` and `20001860` respectively, below
the proposed extension. This proves address confinement, not lossless
serial delivery, absence of races, or recovery from corrupted metadata.

Raw wrappers at `10016abc`, `10016ad4`, `10016aec`, and `10016b04` pass
ports 3, 2, 1, and 0 to the same handler. Ghidra's apparent function at
`10016a00` is an interior entry and its unaffiliated-register decompile is
not used as an independent handler. Evidence: `serial-isr-state-users.txt`,
`serial-isr-ring-instructions.txt`, `serial-isr-entry-callers.txt`, and
`serial-isr-wrappers.txt`. The machine-readable inventory no longer lists
the serial producer bound as pending. Other computed writers, loader/ABI
integration, and installed/live agreement remain unproven.

### Offline far-call and initialized-state link experiment

`tools/build_ahb_link_probe.sh` links the existing lifecycle probe's five
operations into `200020a4` and an isolated caller at `1001731c`. This is a
separate ELF, not a modification of the installed monitor. The distance
exceeds direct Thumb BL reach; LLD generates a 10-byte MOVW/MOVT/BX veneer
using caller-saved R12 and the odd Thumb target `200020a5`. The near wrapper
preserves LR and maintains eight-byte stack alignment. Near wrapper plus
veneer totals 18 bytes; this is not the cost of integrating all call sites.

The extension is 268 bytes, ending at `200021b0`. Its 28-byte lifecycle state
at `20002194` is explicitly present as zeros in the extracted PROGBITS
section, not omitted NOBITS that would rely on the stock startup clear.
No unresolved relocations remain. Two independent runs produced:

- entry SHA-256 `284afe241e21150481926c59136fb704b72ee71cf47075d26a11c0bc50cc06bb`
- extension SHA-256 `890114224d7ac0bb338695a561cce7936e33f783bd058f2132cf00dede4e515a`

`tests/test_ahb_extension_link_probe.py` rebuilds twice and checks exact
veneer bytes, repeatability, packaged zero state, section type, relocation
absence, and physical ceiling. This establishes compiler/linker feasibility
for this helper. It does not prove execution permission/MPU state, full
adapter ABI/stack budgets, actual loader delivery, memory ownership, or
live behavior. No TMF/envelope is produced and no USB operation occurs.
The actual integration must keep the installed near payload, include every
needed veneer, and extend the third loader element with corrected integrity
fields; none of those are implied by this isolated link experiment.

### Offline third-element extension geometry

`tools/probe_ahb_element_extension.py` accepts only the pinned decoded stock
image and a nonempty payload no larger than 8028 bytes. It constructs the
extension in memory: inserts one zero alignment byte after the third
element's old end, appends the payload, increases that descriptor's length
and next offset, moves the primary/secondary split, and refreshes checksums.
Its CLI prints a report only; it writes no decoded image or installable TMF.

The actual 268-byte link-probe payload grows the image by 269 bytes and
produces in-memory SHA-256
`caba8d5d365df48eeb4a6bba6164eb76d0f5899cbc6b1bcc7d818716e696ba65`.
The first two elements' descriptors and data remain unchanged, the original
third-element data is retained, and every secondary byte remains identical.
Tests compare every original byte at its shifted position, permitting only
the split/primary CRC and final descriptor length/next fields to change.
Sizes 1, 268 and the exact 8028-byte ceiling pass; zero, oversized and
unknown-stock inputs are rejected. Five combined geometry/link tests pass.

This does not install or redirect execution into the helper. It is based
on stock, not the currently installed monitor image; combining the existing
near payload with this extension remains necessary. Successful parsing and
CRC validation alone do not prove the actual loader's byte/word copy
semantics, enclosing archive/slot bounds, MPU execution permission, or
runtime ownership. Those checks still precede any installation.

### Comparative bootloader copy semantics (not a TT acquisition)

The available bootcode body remains the third-party AMPLIFi 75 SPI dump,
SHA-256 `eb77f24877761d9c90dbbd79b06227d00d1f4d9b80aa6ec48e79f7f2056eca33`.
It must not be labeled the TT's actual loader. Fresh raw exports are
`comparative-loader-chunks.txt`, `comparative-loader-copy-instructions.txt`,
`comparative-loader-copy-tail.txt`, and `comparative-loader-copy-body.txt`.

In its flags-bit-zero path, `1f04` reads each 12-byte descriptor and requests
128-byte source chunks, but passes only `min(remaining,128)` to copy routine
`26b0`. It subtracts that count and advances the destination by the same
count. The copy routine first handles `length >> 2` words, then explicitly
copies trailing bytes at `27fc..2850`; it does not round destination writes
up to a whole word. The TT stock header's word at 0x20 is zero, consistent
with selection of this path in that comparative implementation.

`tests/test_comparative_loader_copy.py` pins the dump and key raw sequences
and checks the chunk/remainder arithmetic for boundary sizes. This is not
CPU emulation and does not verify the source reader's positioning, the
alternate encrypted path, or the TT bootcode's identity. Stock's odd third
length 0x843 and prior successful first-element growth remain independent
TT-specific evidence consistent with byte lengths; neither proves every
new third-element behavior. Exact TT loader verification remains open.

### Real-bridge data-only relocation experiment

The historical health response reports CPUID/AIRCR/fault state, not MPU
configuration. A direct-literal scan of stock image 0 into `e000ed90..edc0`
has no hits, which cannot exclude computed register access or inherited
protection state. No claim of executable AHB permission follows.

Instead, `tools/build_ahb_state_probe.sh` now builds the actual task-enabled
bridge, runs its existing host tests, and separately relinks only its
548-byte `.payload.state` to `200020a4..200022c8`. Code remains in the
original SRAM bank. The experimental linker is under `tests/`; the normal
builder and installed configuration are unchanged. This is a data-only
expansion route and does not require instruction fetches from AHB SRAM.

Two independent builds produce 2718 bytes of near code, ending at
`10017dba`, leaving **582 bytes** under the existing ceiling versus 32 in
the baseline. The state output contains the original `TTB3` signature and
544 zero bytes in a WA (not X)
PROGBITS section. The hook remains byte-identical; all named functions stay
in local SRAM and no unresolved relocations remain.

- near code SHA-256 `4d19bcc7f5d9fc9d3b9f7241bf5c8ed1fb53a69cf6bc6a329c6eb8e980756f8e`
- state SHA-256 `af3a72015a75a0a30226a65e8368242bee50afc11b6ca925e07ccbba649e5daa`

`tests/test_ahb_state_probe.py` repeats the real-bridge builds and checks
those placement properties. Host tests exercise logic, not the relocated
ARM binary or DMA visibility. Runtime ownership, initialized loader delivery,
AHB data accessibility, SD/DMA/cache assumptions and combined reader cost
still require audit. No image was packaged and no device accessed. This
route can free space without removing existing features or requiring an
executable AHB extension; it does not by itself complete the reader.

### Combined bridge plus lifecycle placement

The state-only probe now accepts `--with-lifecycle`, compiling and retaining
all five existing lifecycle operations alongside the real task-enabled
bridge. There is no garbage collection hiding unused operations from the
size result. Code occupies 2954 bytes in `1001731c..10017ea6`, leaving
**346 bytes** for adapter glue under the original ceiling. This is a fit
measurement, not a claim that all remaining glue fits.

AHB data totals 576 bytes: the 548-byte initialized bridge state followed
by the zero-initialized 28-byte lifecycle at `200022c8..200022e4`.
The bridge sector buffer remains `200020c8..200022c8`: 512 bytes, word
aligned, no overlap with lifecycle state. All executable functions stay in
local SRAM. Compiler stack reports show at most 16 bytes per lifecycle
function; callers, interrupts, and the adapter's aggregate stack are not
included in that number.

The combined build hashes are:

- near code `d549dbe6dfe0faa0be42aa57721bbb2eb376b7038fb43a473887812ba8ab3b78`
- initialized state `de99215d9e739c29763427b86db45c3a2972443a10e80dd8c88d0ead3662367f`

The repeat-build regression covers both baseline state-only and combined
variants, checks that all five operations survived linking, verifies the
state image including the original TTB3 signature, and checks no function
was placed in AHB. These operations are still not called by the monitor:
stock request-ID reservation, whole-frame serialization, reply interception
and the bounded USB-facing adapter must be implemented before this becomes
a usable reader. No live transaction or image packaging occurred.

### Combined reply-routing cost measured

`build_ahb_state_probe.sh --with-reply` adds the actual bounded reply route
through an offline wrapper using the same lifecycle state. The complete
bridge, all lifecycle operations, and normalized reply parser/router occupy
3134 near-code bytes, ending at `10017f5a`: **166 bytes remain**. AHB state
stays at 576 bytes. The router is 180 bytes and its compiler-reported frame
is 20 bytes; this is not a total stock receive-worker stack budget.

Code SHA-256 is
`127d6ff2966b0f7d86b6442461fc72a4116d429c348f32720c9aec4e9dea23f1`;
state retains the combined lifecycle hash above. The repeated-build test
now covers three variants and verifies presence of the router, unchanged
hook, initialized state, local-only functions and unresolved-relocation
absence. No stock receive hook invokes it yet.

The 166-byte remainder is not a budget approval for the full adapter:
global ID exclusion, whole-frame admission/serialization, USB-facing request
and status handling, and stock-hook trampolines are still absent. This
measurement must drive integration rather than assuming host-tested helper
costs are the complete firmware cost. No image packaging or device access.

### Split local-bank reader fit

The offline `--split-reader` variant keeps the real bridge's 2718-byte
code in the first local bank and places all lifecycle/reply operations in
`10089930..10089ad0` (416 bytes). Mutable state remains the same 576-byte
AHB image. This leaves 582 bytes in the first local tail and 1328 bytes in
the second tail, without executing code from AHB or removing any operation.
The normal installed linker/build configuration is unchanged.

Reader code SHA-256:
`36eabbf14b93374b578b98707bd67ba87186c3697bd26b102fd219c69a3cc2a4`.
Near bridge code and AHB-state hashes match the prior state-only and combined
state variants respectively. The test repeats all four build variants,
checks every named function falls in its allowed local bank, and verifies
the extracted reader section, initialized state and absent relocations.

An initial experiment ordered executable output sections backwards and
LLD rejected its file layout. Ordering them by ascending runtime address
and explicitly excluding the reader objects from the near-code wildcard
resolved that build error. No failed output was packaged or installed.

This is a fit result, not completed integration. Stock hooks still do not
call the reader; cross-bank hook instructions and stack budgets remain to
be verified. The second SRAM tail's runtime ownership and loader delivery
are still required gates, alongside those for AHB data. This provides a
concrete expansion route if 166 near bytes cannot accommodate all glue.

Preferred next direction: establish AHB tail ownership, then extend the
third primary load element with separately linked code/state; alternatively
extend the second element for its 1744-byte tail. Neither relocation is
implemented or authorized by the scans alone. Both would require loader
integrity updates, cross-region branch/ABI checks, startup/runtime ownership,
and deterministic candidate/rollback verification. Unlike SPIFI changes,
these are primary load elements, matching the existing SD-based boot route.
The separate SPIFI/U6 region is a larger-code alternative but still lacks a
proven update/rollback path through the current SD-only bridge.

No device memory reads/writes, flash writes or installation occurred.

### All 22 AHB-tail literal candidates classified

`ClassifyLiteralSites.java` reports instruction overlap and references to each
candidate's four bytes without treating the candidate value as a pointer.
The read-only run is preserved in `ahb-tail-all-candidate-classification.txt`.
All 22 sites now have a non-pointer explanation in the inspected image:

- 18 consist entirely of bytes from adjacent/overlapping Thumb instructions.
  Examples include a wide immediate followed by `movs r0,#0`, and model-ID
  setup instructions followed by the same zero assignment.
- `10010b3e` crosses the high half of the MMIO literal `4000301c` and the
  following `movs r0,#0`.
- `1000cad2` crosses two aligned literals: `4000400c` at cad0 and `00202000`
  at cad4. Recorded reads target cad4, not a pointer at cad2.
- `10010a33` crosses null-terminated formatting strings: terminator, dot,
  terminator, space. It is not a reference to `20002e00`.
- `1401066e` crosses spacing/ASCII-art strings around `"   -"` and `"   A"`.

Additional byte evidence: `ahb-tail-literal-crossing.txt`,
`ahb-tail-config-crossing.txt`, `ahb-tail-secondary-string.txt`.
This removes the unclassified literal candidates as positive ownership leads.
It does **not** prove the RAM unused: computed/code-as-data reads, aliases,
allocation extents and DMA can exist without a literal pointer into the tail.
Next audit should follow AHB-backed pool/buffer constructors and their end
limits, not repeat the same zero-reference scan. No memory placement granted.

Status: no additional placement authorized. Offline investigation only;
installed task-snapshot firmware is unchanged.

### Fixed-pool constructor follow-up

The six recorded direct calls to `10014454` resolve to three constructors.
Raw caller instructions and literal bytes establish these backing ranges:

| Constructor | Backing storage (half-open) | Bytes |
| --- | --- | ---: |
| Transport `10009628` | `10000cc0..10000f40` | 640 |
| Storage `1000d2b4` | `10007ad8..100086e0` | 3080 |
| DSP `100821e6`, context `10003f60`, offset `200` | `10004160..10004188` | 40 |
| DSP, offset `254` | `100041b4..10004334` | 384 |
| DSP, offset `400` | `10004360..100045c0` | 608 |
| DSP, offset `684` | `100045e4..100047e4` | 512 |

The transport pool context is `100009d8`; its worker stack is separately
passed as `10000a1c` with length `280`. The storage pool context is
`100086e8`. Constructor `10014454` clears the supplied backing length and
seeds entries from backing+8 using its configured stride; these are fixed
backings, not evidence of a general heap growing into an AHB bank.
None of these six supplied ranges overlaps either candidate tail.

Evidence: `pool-constructor-ownership-callers.txt`,
`pool-transport-constructor.txt`, `pool-transport-literals.txt`,
`pool-storage-constructor.txt`, `pool-storage-literals.txt`, and
`pool-constructor-body.txt` under `evidence/derived/firmware/phase6/`.
This narrows one allocation path only: indirect calls, other allocators,
audio/DMA buffer bounds and computed accesses remain to be audited.
It does not authorize placement or change the installed firmware.

### USB audio descriptor backing established

Raw setup at `1000bd24` handles both directions (the prior decompiler view
from `1000c3f0` had removed the other branch as unreachable). It builds four
32-byte descriptors, advances sample buffers by 56 bytes per descriptor,
then links descriptor 3 back to descriptor 0 at `1000bddc`.
Constructor literals at `1000c524..1000c530` establish:

| Use | Backing range, half-open |
| --- | --- |
| Playback OUT descriptor array | `2000d400..2000d480` |
| Capture IN descriptor array | `2000d800..2000d880` |
| Capture IN four sample slots | `20000ad8..20000bb8` |
| Playback OUT four sample slots | `20000e58..20000f38` |

The sample slots fill the gaps between the previously mapped audio rings.
Capture startup clears 56 **words** (224 bytes), not just 56 bytes. Initial
descriptor lengths come from context+0x0c (48 bytes for IN) and +0x10
(56 bytes for OUT), as initialized by `1000c440`; slot stride remains 56.
The descriptor's second page pointer computes `(buffer+0x1000)&~0xfff`.
For these slot bases that is `20001000`, also below the candidate tail;
its existence alone is not evidence of a transfer using the whole page.

This establishes the initial audio DMA backing, not all future transfer
lengths. Capture completion reloads context+0x48 into the descriptor length
and copies to its saved buffer pointer. Writers of that field and other
DMA channels remain to be bounded before authorizing the AHB tail.

Evidence: `audio-dma-constructor-literals.txt`, `audio-dma-arm-entry.txt`,
`audio-dma-arm-instructions.txt`, and the existing constructor/callback
exports. `tests/test_audio_dma_placement.py` pins image identity, literal
bases, stride/count/link instructions, startup word stepping and interval
arithmetic. It deliberately makes no whole-device ownership claim.

### Capture completion length selector bounded

The previously unresolved context+0x48 value has a concrete writer at
`1000bc90` in `1000bbd8`. It reads capture ring produced-minus-consumed
words and selects the following transfer byte counts:

| Condition | Bytes |
| --- | ---: |
| context+0x5c bit 0x10 clear | 48 |
| bit set, unsigned occupancy <=69 words | 40 |
| bit set, occupancy 70..97 words | 48 |
| bit set, occupancy >=98 words | 56 |

All paths reaching this store assign one of those constants, even if the
occupancy arithmetic wraps. The maximum equals the slot stride; the last
capture slot therefore ends no later than `20000bb8`. This is not a claim
that corrupt ring state is otherwise safe.

The callback is not found by looking only for direct calls to even address
`1000bbd8`: `1000c3b0` loads its Thumb pointer `1000bbd9` from `1000c3c4`
and passes it to `1000c36c`, which calls registration `100130c2` and toggles
the source through `1001321c`. Do not label the event a timer/SOF until the
registration and dispatcher are traced; artifact names are not proof of
event semantics.

Evidence: `audio-capture-length-controller.txt`,
`audio-capture-length-literals.txt`, `audio-capture-length-thumb-callers.txt`,
`audio-capture-timer-register.txt`, and `audio-capture-timer-instructions.txt`.
The image-pinned test now includes the complete byte-count selection
sequence, callback literal and registration call, and all four slot bounds.
`audio-length-offset-users.txt` inventories scalar-offset users; it is not
an alias-complete search for every writer of context+0x48. Other DMA paths
and alias writes remain open. No placement or live command was performed.

### SSP GPDMA double-buffer extent

The generic GPDMA builder `1000f16c` has two recorded direct callers:
SSP transmit `1000dabc` and receive `1000db08`. Each passes width encoding
1 and doubles its incoming count before the builder writes CONTROL's
transfer count. NXP UM10430 table 271 defines width 1 as a halfword.
Thus the worker's argument `0x80` means **256 halfwords / 512 bytes**,
not 128 hardware transfers. The earlier hardware-map wording is corrected.

Worker `1000e960` reads the half index at object+0x18, advances it, and
wraps values greater than one to zero. It calculates offsets with `<<9`,
delivers the completed half to callbacks, and rearms receive/transmit with
the next half and constant argument `0x80`. Startup `1000ec3c` initializes
the index to zero. With the established index invariant, each backing
requires exactly 1024 bytes:

| Direction | Constructor-0 backing, half-open |
| --- | --- |
| SSP receive | `10001340..10001740` |
| SSP transmit | `10001778..10001b78` |

Constructor `100096c4` takes these bases from `1000973c/40` and adds
`index*0x400`; boot's recorded call supplies index zero. These ranges do
not touch either SRAM-tail candidate. The invariant assumes ordinary
startup and uncorrupted object state; this is not an arbitrary-index proof.
The generic builder does not by itself validate that a supplied address
belongs to an allocated buffer, and its direct-call inventory is not an
exhaustive search for direct MMIO writes or computed calls. SD-controller
DMA is a separate path and remains to audit.

Evidence: `ssp-dma-address-builders.txt`, `ssp-dma-address-callers.txt`,
`ssp-dma-count-instructions.txt`, `ssp-dma-rearm-instructions.txt`,
`ssp-doublebuffer-setup.txt`, `ssp-buffer-setup-literals.txt`,
`dma-generic-builder.txt`, and `dma-generic-builder-callers.txt`.
All were generated offline from the pinned image in a read-only project.

### SD/MMC descriptor extent and remaining data-buffer provenance

Builder `1000c890` accepts byte lengths up to and including 32768 and
rejects larger unsigned values. It splits nonzero lengths into chunks of
at most 4096 bytes, using 16-byte descriptors at fixed base `100002e8`
(literal `1000c910`). At most eight entries are written, occupying
`100002e8..10000368`; the next word is the previously identified interrupt
status location, not a ninth descriptor. It publishes this base to SD/MMC
DBADDR `40004088` (literal `1000c914`). No candidate SRAM tail overlaps.

Flags start at `80000018` for the first entry and `80000010` thereafter;
the final entry adds bit 2, other entries add bit 1. NXP UM10430 table 326
identifies these as first/chained/last and interrupt-suppression bits.
Although the final next-address field points one descriptor beyond the
written table, its last-descriptor bit marks the end of data. This does not
establish all controller prefetch behavior. Zero length builds no entries
but still publishes the base: this routine must not be reused as a safe
zero-length diagnostic transfer helper.

The three recorded direct callers are read `1000d09c`, write `1000d184`,
and card initialization `1000cce8`. Raw read-call instructions preserve
the bounded chunk byte count in r1 while deriving the card offset in r9;
the decompiler's one-argument call is incomplete. Initialization uses
context+0x38, with context base `1000008c` from `1000cfb8`.

Unlike the descriptor table, normal data buffers are caller-supplied, and
the builder performs no SRAM range check. Thus descriptor ownership alone
does not close SD DMA overlap. Recorded origins include the sector-cache
reader/writer, sector-copy `1000d26c`, initialization paths in `100802xx`,
and zero-fill `100854d8`. The latter two mapped non-boot helpers allocate
through `1000c7d4` and release through `1000c800`; their allocator and the
cache constructors must be connected to the already mapped fixed pool.
The fragmented `100802xx` decompilation is not valid argument provenance;
use the containing raw routine to finish that path.

Evidence: `sd-dma-descriptor-builder.txt`, `sd-dma-descriptor-callers.txt`,
`sd-dma-builder-instructions.txt`, `sd-dma-builder-literals.txt`,
`sd-controller-context-literal.txt`, `sd-dma-buffer-origin-callers.txt`,
and existing `source-storage-transfer-instructions.txt`.
No SD or TT access was performed. Placement remains unapproved.

### SD data-buffer origins connected to fixed storage pool

Allocator `1000c7d4` and release `1000c800` both load pool context
`100086e8` from literals `1000c7dc` and `1000c808`. This is the pool
initialized by `1000d2b4` with backing `10007ad8..100086e0`, stride 512.
Constructor `10014454` seeds `(3080-8)/512 = 6` entries starting at
`10007ae0`. List pop `100143dc` returns the entry address itself, without
a payload offset or allocation fallback. Consequently the six possible
sector buffers start at `10007ae0 + n*512`, n=0..5, and end no later than
`100086e0`. Their list linkage occupies the same bytes while free; it is
not an extra per-sector header that should be added to the buffer pointer.

Cache constructor `1000c6d4` can accept a caller buffer, but its 12 recorded
direct callsites all pass buffer=0 and exponent=0 in the inspected
decompilation. The raw constructor allocates from this pool when buffer=0,
forces exponent=0, stores that pointer at cache+8 and sector count 1 at
cache+0x0c, then invokes the reload path. These findings connect the known
cache path to a single 512-byte pool entry, rather than a growing SRAM heap.
Direct-call coverage does not rule out computed calls or later field writes.

The previously fragmented boot calls now have raw argument provenance:
`100802aa` allocates and retains the pointer in r5; `100802ba` reads one
sector at card LBA `0x4e000`; `100802e2` and `10080304` write one sector
from the same r5; `1008030c` releases it. The LBA is a card address, not
SRAM. Sector-copy `1000d26c` and zero-fill `100854d8` also allocate through
the same helper. Together these cover the recorded normal read/write
origins discovered in the preceding pass without a candidate-tail overlap.
Card initialization's separate fixed context buffer remains as previously
identified; aliases and unrecorded calls are not certified absent.

Evidence: `sd-sector-buffer-allocator.txt`, `sd-pool-allocator-literals.txt`,
`sd-pool-entry-layout.txt`, `sd-pool-list-primitives.txt`,
`sd-cache-buffer-constructor-callers.txt`, `sd-cache-constructor-instructions.txt`,
`sd-boot-buffer-instructions.txt`, and earlier pool-constructor exports.
All offline; no firmware placement, SD writes, or live requests.

### Generic USB descriptor arrays and transfer boundary

Controller constructor `10011b74` sets context+0x148 to `2000d000` and
context+0x14c to `2000c800`, from literals `10011c38/40`. Its private
software state is `10008c60` (length `0xb8`), distinct from both arrays.
Reset `10011914` clears 384 bytes at `2000d000..2000d180` and 768 bytes
at `2000c800..2000cb00`. The loop at `100119e2` advances the first array
by 32 bytes and the second by 64 bytes across twelve entries, linking
each queue head to its corresponding transfer descriptor. These regions
are separate from the audio descriptor arrays at `2000d400`/`2000d800`
and do not overlap the candidate first-AHB tail.

Transfer population `10011a74` clears one 32-byte descriptor, sets its
termination word to 1, clamps requested bytes to `0x4000`, and inserts
the caller's data pointer. Its four subsequent page-pointer fields all
receive `(buffer+0x1000)&~0xfff`; do not assume this represents four
successive pages or a generally safe 16-KiB buffer. The two recorded direct
callers are `10011f58` and `10011fd8`. Neither descriptor-array placement
nor the length clamp proves the data buffer is allocated for that length;
following those wrappers to concrete callers remains necessary.

Evidence: `usb-controller-buffer-callers.txt`, `usb-controller-buffer-init.txt`,
`usb-controller-backing-literals.txt`, `usb-descriptor-zero-link-instructions.txt`,
`usb-transfer-descriptor-populate.txt`, `usb-transfer-descriptor-callers.txt`.
An attempted export at `10011fe0` failed with a context/instruction overlap:
it is not a function entry in this mapped image. Its empty
`usb-endpoint-transfer-builder.txt` supplies no evidence. Raw inspection
in `usb-transfer-entry-instructions.txt` and the actual caller references
were used instead. The older differently mapped `usb-endpoint-init-10011fe0.txt`
must not be used to infer this image's buffer setup.

### Non-audio USB OUT buffers resolved

The generic receive path is `10013230` event 4 -> `100131bc` ->
`10011f58` -> descriptor builder `10011a74`. Registration `1001326c`
stores the receive buffer at record+4 and requested capacity at record+0x14;
`100131bc` further limits the transfer to the configured endpoint size.
The two recorded registration calls are in `10084558`, which configures
endpoint pairs 01/81 and 02/82 and these OUT buffers:

| Endpoint | Buffer, half-open | Registered capacity |
| --- | --- | ---: |
| 01 OUT | `10004f38..10005138` | 512 |
| 02 OUT | `10005138..10005338` | 512 |

Bases come from `100845c8/cc`; both capacity assignments are immediate
`0x200` in raw instructions. IN registrations pass buffer=0, length=0 and
install a completion-notification handler, so they do not establish IN
payload provenance. The five OUT state records occupy 24 bytes each from
`10004e6c`; five IN records occupy 16 bytes each from `10004ee4`.
All these are in the first local SRAM bank, not either expansion candidate.

EP0 IN helper `100127d2` sends at most 64 bytes per call from context+0x120,
then advances the pointer and reduces remaining length. `100127c8` sends
an empty status response. EP0 OUT event-4 code at `10012f70` instead uses
context+0x2a and the setup packet's length; it has no local 64-byte clamp
at that callsite. Upstream request validation and total buffer bounds
still need auditing; do not infer safe full-request extent from IN chunking.

Evidence: `usb-transfer-wrapper-callers.txt`, `usb-transfer-wrapper-bodies.txt`,
`usb-noncontrol-transfer-callers.txt`, `usb-control-chunk-instructions.txt`,
`usb-out-rearm-instructions.txt`, `usb-stream-receive-callback-users.txt`,
`usb-stream-receive-callback.txt`, `usb-stream-buffer-registration-callers.txt`,
`usb-stream-state-bases.txt`, `usb-vendor-buffer-literals.txt`, and
`usb-vendor-buffer-registration-instructions.txt`. The intermediate
`usb-write-api-body.txt` starts inside another function at `10013224` and
is not a valid entry-point analysis; raw inspection resolved the actual
receive callback at `10013230`. No live transfers were issued.

### EP0 concrete object and unchecked-length concern

USB initialization `1000ba10` supplies object `100059c4` (literal
`1000bafc`) and installs vendor callback Thumb pointer `1000b8fd`
(literal `1000bb10`) through `10013108`. The latter installs adapter
`10012f71` at private-state+0x34 and the application callback at +0x38.
Adapter setup/completion stages pass embedded buffers at object+0x6a
(`10005a2e`, IN) and object+0x2a (`100059ee`, OUT).

OUT event 4 reloads the original setup length at object+0x12e and arms
the generic transfer builder from `100059ee`. In the inspected path,
neither the adapter nor application callback performs a maximum-length
comparison before this arm. Application request `0x68` accepts its
setup-stage OUT path and processes payload at stage 2, after DMA. This
is a **static missing-check concern**, not a live-proven exploit or a
reason to send oversized requests. The 64-byte interval from +0x2a to
the IN buffer at +0x6a makes the absent check worth tracking separately.
The descriptor builder's 16-KiB ceiling is not a 64-byte buffer bound.
Callback ordering/other handlers and full malformed-request reachability
have not been exhaustively proven.

The concrete base is in local SRAM, far from either expansion candidate;
this resolves its ordinary backing location, not overall EP0 memory safety.
Do not confuse the descriptor blob pointers at `20001eec` etc. in nearby
literals with the control object's DMA receive buffer.

Evidence: `usb-control-out-validation.txt`, `usb-vendor-dispatch-registration.txt`,
`usb-vendor-handler-registration-callers.txt`, `usb-vendor-length-prefix.txt`,
`usb-vendor-handler-entry.txt`, `usb-control-object-literals.txt` and
`usb-vendor-stock-handler.txt`. The application decompile has merged-tail
artifacts (including return-value interpretation); raw instructions remain
authoritative. No malformed requests or device operations were performed.

### Independent call-coverage cross-check

New `tools/scan_thumb_calls.py` scans halfword-aligned Thumb BL encodings
in the hash-pinned primary payloads without relying on Ghidra's function
coverage. It finds the same two BL sites into descriptor builder `10011a74`:
`10011f6c` and `10011fec`. The sites have already been verified as code.
It is deliberately a candidate scanner, not a complete call graph: data
can resemble instructions, and secondary code, tail branches and indirect
calls are outside its scope.

This caught an important classification distinction: Ghidra reports the
reference at `10013204` as UNCONDITIONAL_CALL, but raw instructions show
`b.w 10011f58` after restoring registers and LR. It is a tail transfer,
correctly absent from the BL-only scan, not a missing normal call.
`usb-receive-callsite-crosscheck.txt` preserves that sequence. Tests cover
known forward/backward BLs, non-calls, tail-branch exclusion, the exact two
builder sites and rejection of an unpinned image.

The attempted nearby `100845d0` lead resolves to a generic vtable read
adapter, not a proven USB-send entry; similarly `10013328` starts generic
lookup helpers. These exports do not identify non-control IN data sources.
That path remains open and must be followed from actual registered stream
methods or MMIO descriptor writers, not inferred from code proximity.
No new memory placement is justified by this cross-check.

### Tail-call and secondary-payload coverage added

The branch scanner now optionally includes unconditional Thumb B.W and
the separately mapped secondary payload. Defaults retain the original
primary/BL-only behavior. Both modes exclude indirect transfers and
conditional branches, and candidates still require instruction validation.
The expanded scan for `10011a74`, `10011f58`, `10011fd8`, and `100131bc`
finds exactly these eight source sites:
`10011f6c`, `10011fec`, `100127ce`, `100127e6`, `10012e6a`,
`10012f9e`, `10013204`, `10013244`.
The two additions over BL-only coverage are the known tail transfers;
there are no extra secondary-payload candidates for these targets.
Tests pin the complete list and explicitly reject conditional-B.W encoding
under the unconditional decoder to avoid applying the wrong displacement
formula.

The corrected Ghidra reference scan for IN-state range
`10004ee4..10004f33` also returns zero (`usb-in-state-reference-users.txt`),
despite the known constructor loading its base from literal `10013324`.
This is a concrete reminder that destination references alone do not track
literal-loaded runtime addresses. It is not evidence the state is unused.
The next useful path is all-payload literal provenance for this state or
the registered transport methods, not more zero-reference queries.

### USB state literal provenance result

`tools/scan_image_pointer_range.py` now provides a hash-pinned, all-byte-
alignment scan over each primary payload and the secondary payload without
crossing descriptor/payload boundaries. It uses half-open target ranges
and reports candidate sites, not proven pointer uses.
For IN state `10004ee4..10004f34`, the sole candidate is the already known
constructor literal at `10013324`. For the two 12-byte transport records
at `10005338..10005350`, only constructor literals `100845c0` (record+8)
and `100845c4` (record base) occur. Tests pin both inventories, the end
boundary exclusion and rejection of invalid ranges/unpinned images.

Thus this lead does not reveal an additional IN sender. The registration
and completion callback exist, but that does not establish an active
non-control IN data path in this stock image. Computed aliases and direct
descriptor writers remain outside the literal scan's proof. Do not add
an invented sender or mark its buffer provenance complete.

Current placement audit checkpoint: physical capacity, loaded extents,
startup reservations, fixed pools, audio DMA, SSP DMA, SD descriptor/data
origins and concrete USB control/OUT backing are documented. Remaining
work should prioritize direct descriptor/MMIO writers and computed bank
users; repeatedly scanning the same IN-state literal range is exhausted.
No firmware built or installed during this scan.

### Descriptor literal and USB PRIME writer cross-check

All-byte literal scan over `2000c800..2000d180` yields 16 candidates.
Only `10011c38` and `10011c40` are established descriptor-base literals.
The other fourteen have Thumb conditional-branch-plus-`movs r0,#0`
interpretations. Eleven were already decoded; the remaining sites
`10085f18`, `10086860`, `100868fa` were disassembled in the read-only
session and show the same pattern alongside plausible neighboring code.
This removes them as positive pointer evidence, without claiming those
bytes can never be read as data or proving all code is reachable.

The scalar `0x1b0` search enumerates the known USB PRIME accesses in audio
setup, reset, and the two transfer wrappers. Other store sites at
`1000a246` and `1000a9a4` operate on stream bookkeeping (offsets +0x1ac,
+0x1b0 and +0x1c4), not on a proven USB controller base. The search for
the exact address `400061b0` finds no literal candidate; controller-base
plus offset is the already demonstrated access form. Neither result is
an exhaustive MMIO-write proof: it excludes other constant decompositions,
computed offsets, aliases and undecoded instructions.

Evidence: `usb-descriptor-literal-classification.txt`,
`usb-descriptor-unmapped-candidates.txt`, `usb-descriptor-candidate-a.txt`,
`usb-descriptor-candidate-b.txt`, `usb-descriptor-candidate-c.txt`,
`usb-prime-offset-users.txt`, and `stream-offset-not-usb-prime.txt`.
No new USB DMA buffer owner was found. Additional SRAM placement remains
unapproved; the next audit must address computed bank users rather than
repeat these exhausted literal/register-offset searches.

### Newly traced AHB serial-buffer records and computed bank index

Bank-wide origin scanning revealed two 32-byte configuration records:
`10015248` has words 6/7 = `20001760, 100`; `10015278` has
`20000f60, 800`. Initializer `100151e0` copies both through `10015024`
to runtime records `10003b38` and `10003528`, respectively. Worker
`10014ca4` supplies these to `1000f58c`; `10010534` passes the primary
record into serial constructor `1000de24`. The latter copies words 6/7
into driver state offsets 0/4, with indices/counters at +0x10..+0x1c.
This establishes real buffer configuration, not coincidental pointer bytes.
The consumer's count units/wrap logic still need tracing before declaring
the apparent extents `20000f60..20001760` and `20001760..20001860` safe.

The same driver setup exposes an additional **computed AHB user**:
`10010534` forms `20000000 + byte[100007d2]*0x408`, publishes that
pointer to `10008838`, and clears through it. The byte index and clear
length must be resolved; a generic byte index could reach beyond the
candidate tail. Do not assume the intended number of instances from
the physical bank size. This is the next concrete ownership lead.

Evidence: `ahb-bank-pool-literal-users.txt`, `ahb-config-records.txt`,
`ahb-config-consumer.txt`, `ahb-config-destination-literals.txt`,
`ahb-config-runtime-consumers.txt`, `ahb-buffer-driver-init.txt`,
`ahb-buffer-driver-configure.txt`, `ahb-serial-buffer-constructor.txt`,
and `ahb-computed-buffer-literals.txt`. Early filenames containing
"pool" are tentative labels; the recovered consumer is the serial driver.
No placement was authorized and no live operation was performed.

## Corrected fill-run inventory

`tools/find_firmware_fill_runs.py` still used the retired assumption that
all primary bytes after file offset 0x60 were contiguous at the header base.
It now uses `parse_primary_elements`, scans each payload independently,
excludes descriptors/padding, and maps results through the corresponding
element destination. Secondary mapping remains independent. Invalid element
chains and nonpositive minimum lengths are rejected.

On pinned stock image 0 (SHA-256
`3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e`),
the complete result for runs of at least 64 identical 0x00/0xff bytes is:

| Region | File range (half-open) | Runtime range (half-open) | Bytes |
| --- | --- | --- | ---: |
| secondary, zero fill | 0x19115..0x192f0 | 0x1401130d..0x140114e8 | 475 |

There are no qualifying runs in any of the three primary load elements.
This excludes one simple space-recovery approach, not all available memory:
non-fill bytes may be replaceable only after ownership/control-flow proof,
and RAM outside the load elements still requires hardware/ownership proof.
The secondary zero run is **not** established unused; it may be table data.
It is also in U6's SPIFI mapping: writing a changed secondary object to the
SD slot alone previously did not install it in U6. Do not target it through
the current SD bridge as though it were boot-loaded primary RAM.

Four regression tests cover synthetic noncontiguous primary elements,
the high 0x2000xxxx element, descriptor exclusion, exact byte mapping,
malformed-chain rejection, minimum bounds, and the pinned stock inventory.

## Current placement limits and next checks

- Installed code ends at 0x10017ff0; the audited local-SRAM ceiling is
  0x10018000, leaving 16 bytes.
- Startup clears 0x10000000..0x10008edc and reserves the process stack and
  guard at 0x10016b1c..0x1001731c. Those ranges are not expansion space.
- Scheduler record 16 and its idle stack are reserved; see
  `PHASE6-USB-DSP-TASK-CONTEXT.md`.
- The second primary element ends at 0x10089930. Its following addresses
  are a lead, not proven spare physical RAM. Establish the exact bank's
  implemented extent, startup/runtime users, and computed accesses before
  expanding this element. Apply the same ownership audit to the AHB region;
  audio and USB structures already occupy portions of it.

No memory allowlist, linker ceiling, firmware image, or device state was
changed by this investigation. Phase 6 remains incomplete.

## Second-bank tail and corrected reference scan

NXP UM10430, chapter 2, table 5 specifies 40 KiB local SRAM at
0x10080000 for LPC1820. Its half-open extent ends at 0x1008a000.
Compared with the stock element end 0x10089930, this leaves a physical
tail of 0x6d0 (1,744) bytes. Source:
https://community.nxp.com/pwmxy87654/attachments/pwmxy87654/lpc/34386/1/UM10430.pdf
This establishes physical address capacity, not free ownership.

The previous `TraceRangeReferences.java` used the reference iterator that
starts at a **source** address while treating its results as sorted by
destination. It could skip incoming references or terminate early. It now
iterates destination addresses and enumerates references to each one.
Prior range scans made with this script must not be used as negative
evidence without rerunning them. This correction does not invalidate actual
positive references already verified in raw instructions.

The corrected script compiled and ran in the read-only image-0 project:

- Positive control 0x10009590 finds the known READ at 0x100094e8.
- Range 0x10089930..0x10089fff finds zero recorded references.
- Artifacts: `reference-range-positive-control.txt` and
  `second-sram-tail-references.txt` under `evidence/derived/firmware/phase6/`.

Independent `tools/scan_second_sram_tail.py` hash-pins stock image 0 and
scans all byte alignments in all three primary payloads and the secondary
payload for little-endian words from the tail start through its one-past-end
address. It found zero literal candidates. It excludes descriptors and
never scans across payload boundaries. Both results are only negative
search evidence: address arithmetic, alias accesses and dynamic ownership
remain unresolved. No tail read/write or candidate installation occurred.

## Bank-wide store audit

`second-sram-bank-references.txt` records 4,137 Ghidra references into
0x10080000..0x1008a000 (inclusive), none classified WRITE. This covers
recorded references only, not indirect stores.

`AuditConstantStores.java` then decompiled all 1,144 currently defined
functions without a decompilation failure. All 2,431 high-pcode STORE
addresses remained unresolved by its deliberately small constant evaluator;
zero hits therefore supplies **no additional non-write proof**.
`second-sram-constant-stores.txt` retains counts and sample expressions.
For example, startup's store at 0x10009020 takes its pointer from the
memory-backed literal at 0x100090b4. Treating that varnode's storage address
as its value would be wrong. Resolving mutable literal loads requires
separate value/ownership evidence, not an `isAddress()` shortcut.

Next useful analysis is raw-instruction literal-load/store tracing and
startup copy/clear destination bounds, rather than repeating this unresolved
high-pcode scan. The bank-tail placement gate is unchanged.

## Checked startup reservations

`tools/stock_startup_ranges.py` pins the entire stock image and extracts
the literal-backed destinations from the inspected raw startup instructions.
It reports all three loader payload ranges, the zero loop's half-open
0x10000000..0x10008edc range, the 0x600-byte process stack, and the
0x200-byte guard ending at the initial MSP 0x1001731c. It cross-checks
stack/guard adjacency and the vector's initial MSP value.

The pre-clear argument-copy destinations resolve to 0x10016274,
0x10016214 and 0x1001627c. The scheduler-start result goes to 0x10009150.
All four are already within the first loaded element, not in the second
bank tail. The zero loop at 0x10009080 receives its start/end from
0x10009098/9c. Guard fill at 0x100090d6..de uses the base and length
from 0x100090a8/ac. Process-stack initialization is handed to 0x100094c8.
Raw evidence is `task-switch-instructions.txt` and
`task-storage-startup-instructions.txt`.

Four passing tests verify exact intervals, fixed destinations, half-open
boundaries, hash pinning and invalid proposals. The previously faulting
0x10016b1c placement is explicitly rejected; the current payload start and
the second-bank tail have no overlap with these startup reservations.
The candidate builder now applies this additional payload-overlap rejection
alongside its existing linker/physical ceiling checks. No candidate was
installed or built during this change; deterministic firmware bytes are not
claimed from these unit tests. The analyzer explicitly reports incomplete
runtime ownership: absence of startup overlap alone never authorizes the tail.

## Size experiment without relocating code

Changing all diagnostic setup predicates to whole-word comparisons increased
the opt-in payload from 3,284 to 3,300 bytes. That experiment was reverted.
Converting the eight clock-snapshot reads to an immutable address table and
a fixed eight-iteration loop reduced the opt-in payload to 3,280 bytes
(20 bytes headroom). The same eight volatile 32-bit reads occur in the same
order; request predicates and response layout are unchanged. No feature was
removed, and no new address is readable.

Two independent builds under `/tmp/tt-clock-table-build-20260830` and
`/tmp/tt-clock-table-repeat-20260830` produced identical payloads with SHA-256
`32aa695be4412d34ed604fbcbf9e2ce275d1bd9397c1eb75992051a20ef22282`.
Both host-test runs passed. The linked table at 0x10017d6c contains exactly
the eight source addresses. These temporary builds are offline experiments,
not installation/rollback artifacts; no TMF was packaged or flashed. The
installed firmware remains the previous task-snapshot image. Host tests do
not execute the real MMIO reads, so this is not a live-equivalence claim.
Four bytes recovered is insufficient for the planned DSP diagnostic by itself.

## Shared CRC implementation

The bridge and monitor contained equivalent reflected CRC-32 update loops.
`firmware/tt-crc32.h` now defines the common state-update contract, with
`tt-crc32.c` supplying the firmware implementation. The bridge build enables
`PHASE6_SHARED_CRC` for the monitor and compiles the implementation without
LTO so constant-argument specialization cannot duplicate it. Standalone
Phase 3 builds retain their original inline CRC and audited size contract.
Host tests use the same header implementation.

Two task-enabled builds produced exactly 3,220-byte payloads, SHA-256
`4616d28e69373fa8c6fc88da329bbbd13ba7f8003036b1a350aba7b33360c920`.
There is one linked 44-byte `tt_crc_update` at 0x10017cc0, called by both
monitor and bridge. The payload ends at 0x10017fb0, leaving **80 bytes**.
The shared routine pushes 16 bytes; the bridge frame remains 80 bytes.
Stack depth must be included in the next candidate audit, not inferred only
from the code-size reduction.

Both bridge host-test builds passed. The shared and original monitor
host tests passed and printed identical protocol vectors (ping, capabilities,
cross-region/final/out-of-range reads and unknown command). The bridge build
now also runs the shared monitor host test. Temporary build directories are
`/tmp/tt-shared-crc-final-20260830` and
`/tmp/tt-shared-crc-repeat-20260830`; these are not installation artifacts.
No device writes or installation took place. This recovers room within the
existing audited address range without declaring the second-bank tail free.
