# Retained diagnostics and lifecycle merge

2026-08-31. Offline placement/execution evidence only. Phase 6 remains open.

`tools/build_ahb_state_probe.sh --with-live-diagnostics-lifecycle` now combines
AHB monitor/AHW1/DTX1/SWV1, root invalidation, reader/completion bookkeeping,
the shared-core metadata lifecycle, and the real IN attribution provider.
No image has been packaged or installed from this profile.

The initial merge failed correctly: the larger AHB state/code displaced
completion ingress into the old metadata snapshot span and pushed flush
helpers beyond implemented RAM. A first near-code relocation then exceeded
the metadata commit boundary by 16 bytes and exposed inherited linker load
address underflow. Explicit load addresses and split helper placement resolved
these failures without changing a physical-memory limit.

| Section | Start | Bytes |
| --- | --- | ---: |
| Near payload | 1001731c | 2686 |
| Flush initializer | 10017d9c | 280 |
| Flush task adapter | 1402f144 | 138 |
| Flush entry/veneer | 20003f74 | 42 |
| Metadata snapshot helper | 1402e8e8 | 108 |
| Metadata lower entry | 1402e954 | 76 |
| Mixed AHB diagnostic code/state | 200020a4 | 1344 |
| IN attribution | 1402fedc | 224 |

The monitor remains at 200022c8; submission state is now 20003ee8. The
metadata helpers occupy a gap between cancellation initialization and its
entry adapter. The flush task adapter occupies the gap following the status
route. Linker assertions and a sorted all-section overlap audit protect the
boundaries. Far-call veneers explain growth of the relocated flush adapters.

`test_retained_lifecycle_layout.py` verifies independent-build byte equality,
symbol bindings, nonoverlap, and actual combined diagnostic/completion/capture
execution. Together with the two earlier retained-diagnostic profile tests and
status-route suite, **67 tests pass in 158.18 seconds**. Internal execution
matrices include 50 diagnostic cases, 16 completion resolution/retirement
cases, 16 publication cases, four publish/claim/retire chains, and eight full
stock IRQ capture cases for the new layout. These are emulation results, not
hardware DMA or scheduling measurements.

## Cleanup relocation defect and correction

The initial `tests/metadata_transfer_finish_arm_probe.c` embedded old AHB addresses
200023e8 (epoch), 20003cac (submissions), 2000384c (events), and 20003ccc
(completion bindings). Its four references now use linker symbols, with the
historical addresses retained only in the isolated test linker.

The merged-layout suite now loads the actual split cleanup sections and shared
helpers, initializes state at ELF-resolved addresses, and executes 25 cleanup
success/fault scenarios. Writes must stay within permitted ownership records
under PRIMASK; rejected cases make no writes. Successful cleanup preserves
queued future work and publication history. Old AHB addresses are not seeded
as alternate state. Isolated cleanup plus double-build merged-layout suites
pass **26 tests in 113.55 seconds**, including the previous diagnostic,
completion and capture execution matrices and full section-overlap checks.
No live I/O or installation occurred.

The cancellation terminal remains a harness binding. Producer coverage, failure containment,
hardware attribution/retirement, full packaging and live validation remain
required. The installed diagnostic firmware is unchanged.

## Cancellation terminal continuation audit

The remaining `tt_metadata_cancel_terminal` placeholder cannot simply target
stock `10012f64`. That tail clears busy at `10004b68` unconditionally and
branches to wait at `1001280c`, leaving the selector unchanged. A cancellation
integration that releases busy before yielding permits a new callback to own
that mailbox; returning through the old tail then releases the new event's
busy flag. A subsequent callback can overwrite its selector.

`test_stock_task_tail_mailbox.py` executes the actual stock callback, tail and
wait call across four incoming selectors and both inherited masks. It observes
the new event accepted, old tail clearing its flag, and another event accepted
over it. Signal and wait remain spies; this is a counterfactual integration
sequence, not a claim about ordinary stock scheduling. Together with the
existing handoff and task CFG tests: **13 passed in 0.27 seconds**.

Terminal integration must preserve the saved event identity through retirement
and enter the custom event-consumption path, with separate failure containment.
It must not clear the stock mailbox indiscriminately or fall through to stock
phase-3 retransmission. No terminal binding or firmware image was changed by
this audit; implementing that task-loop/terminal connection remains open.

### Queue-driven task-loop ingress

`tests/reader_task_loop_route.S` adds the offline ingress for that connection.
It calls the existing task event-acquisition ABI with the constructor-reserved
private record at 10004e5c. RETRY invokes acquisition again (the real acquisition
adapter waits before returning RETRY); DISPATCH validates code 1..7 and enters
the original stock compare/table with r3=code-1. It never reloads the stock
mailbox selector. STALE has a separate cleanup destination; PENDING, ERROR,
unknown results and malformed dispatch codes go to mandatory containment.
Neither path discards the claim or clears the mailbox.

Two deterministic route builds and **90 ARM cases pass in 0.60 seconds**.
The test executes the route and actual stock table, deliberately poisons the
old selector, and checks exact destinations, optional RETRY, aligned calls,
callee register/SP preservation, and unchanged private record/mailbox. Event
acquisition and stale/fault handlers remain spies in this isolated test.

This is not an installed task-loop replacement: constructor binding, tail
retirement, stale/fault implementations, combined placement and end-to-end
execution with real acquisition still remain. Stock event 5 intentionally
maps to the original common tail; that tail also needs replacing before live
use. The route is not a cancellation proof provider or complete terminal.

### Connected task acquisition execution

`test_reader_task_loop_connected.py` now links and executes the route with the
actual aligned task adapter, execution-mode/task admission, event-pump code and
queue claim implementation. Fifty-six cases cross event codes 1..7 with queued,
stale, already-active, failed queue, wrong task, masked entry, wait-then-event,
and wait-failure scenarios. Stock wait is the only acquisition-side spy; the
wait-then-event case models a producer publishing while asleep, not a real IRQ.

The real code claims exactly one queued event, preserves the next queued event,
routes stale work to cleanup without dispatch, preserves an already-active
claim, rejects invalid task context, and latches failure when wait fails. Its
RETRY path reclaims the queue rather than reading the poisoned stock selector.
Private record/queue writes, PRIMASK restoration, task SP and unchanged mailbox
are checked. Together with the route-only suite: **146 passed in 1.31 seconds**,
including deterministic independent builds of the connected code.

Stale/fault terminal handlers remain stop destinations, and actual scheduler
service, IRQ publication, combined allocation, constructor and task-tail
bindings are still open. No live device commands or installation occurred.

### Task-loop ingress in the retained layout

`--with-live-diagnostics-task-loop` adds the route at 10017eb4, immediately
after the relocated flush initializer. It is 94 bytes, ending at 10017f12,
with 18 bytes before metadata commit at 10017f24. Linker assertions protect
both neighbors. No existing binary section changes versus the corrected
retained-lifecycle baseline; only `task-loop-route.bin` is added.

The route calls the real task adapter at 20003b14 and event pump at 200037a0.
`test_retained_task_loop_layout.py` compares the baseline and two independent
route builds, reuses the full retained diagnostic/completion/cleanup/capture
checks, and executes 56 queue-dispatch scenarios at ELF-resolved addresses.
Together with the isolated connected test, **57 tests pass in 169.68 seconds**.
The stock wait remains a spy for deterministic scheduler outcomes.

Constructor/stock-loop patching and task-tail retirement remain unimplemented.
Stale and failure routes still target explicit harness addresses 10001081 and
10001061; they are not installed handlers. No image packaging or live access
occurred. This is combined placement and selected execution proof only.

### Software-event task-tail implementation

`reader_task_tail_route.S` now calls the actual bound-completion-aware event
retirement guard on the constructor-reserved private record, with aligned
stack and preserved task registers. Exact success transfers to the custom
queue loop; rejection transfers to mandatory fault containment. It does not
clear the stock mailbox. Completion codes 2/3 are always rejected by this
software-only path: their descriptor and binding cleanup remains separate.

`test_reader_task_tail_route.py` builds the route and real guard twice and
executes 56 event/fault cases. Successful software-event retirement clears only
the matching active/private records and preserves queued future work and
serial history. Identity/task/mask rejection preserves the records; an already
failed queue may reassert its existing sticky failure word. With the stock-tail
counterexample tests, **64 passed in 0.60 seconds**. The initial write checker
incorrectly disallowed that same-value sticky-failure store; the checker now
allows exactly that store, without permitting ownership release on failure.

The tail remains isolated, with loop/fault destinations observed as stops.
Combined placement, constructor/tail hooks, completion-success receipts and
stale/fault implementation remain open. No firmware or device was changed.

### Connected retirement-to-next-event execution

`test_reader_tail_to_next.py` joins the real software tail, retirement guard,
queue-loop route, task adapter, event pump and stock dispatch table in one
execution. Fourteen cases cross prior codes 1..7 and current/stale next-event
epochs. For software events, the old claim and private record are cleared
before loop entry, the queued next record remains intact, and acquisition
claims it without waiting or signalling. A stale next event goes to cleanup,
not stock dispatch. Prior completion codes 2/3 retain ownership and go to the
fault destination instead of using software-only retirement. The poisoned
stock selector and mailbox busy flag remain untouched throughout.

Independent connected builds and the tail/acquisition regression suites pass
**126 tests in 1.97 seconds**. Event handlers are not executed; dispatch and
stale/fault destinations remain observation stops. This does not prove IRQ
publication, DMA retirement, scheduler service, or installed task-loop wiring.
No device commands or firmware changes occurred.

### Software tail in the merged layout

`--with-live-diagnostics-task-tail` adds the software-only tail at 1402ffbc.
The initial link exceeded the remaining 68-byte flash gap because far calls
required linker veneers. Explicit literal-address call/jump instructions
replace those veneers; the resulting tail is 60 bytes, ending at 1402fff8
with eight bytes below the unchanged flash boundary. It uses the existing
completion-aware retirement guard at 2000da68 and queue-loop route at 10017eb4.

The changed branch implementation passes **70 isolated tests in 1.23 seconds**.
`test_retained_task_tail_layout.py` passes its full double-build verification
in **116.25 seconds**, including prior retained diagnostic, completion, cleanup
and capture checks plus all fourteen retire-to-next-event cases using actual
linked addresses. Completion codes 2/3 remain rejected by this path.

No constructor, stock loop or stock tail patch is installed by this profile.
The cancellation terminal and stale/fault destinations remain unresolved
behavioral obligations, despite their explicit linker bindings. The near and
flash regions are now tight; future additions must demonstrate placement
without losing diagnostics or expanding physical bounds. No image was flashed.

### Completion cleanup of the task-private event

The successful-transfer ARM cleanup adapter now has an explicit offline
`TT_TASK_PRIVATE_EVENT` mode. Instead of constructing a temporary OUT event,
it validates the constructor-reserved record at 10004e5c against the saved
event serial, epoch and OUT-completion code before passing that record to
the existing atomic transfer-finish policy. Only successful identity-bound
cleanup clears the task record along with transfer ownership; failure retains
it. This avoids inferring completion from an empty active slot after cleanup.

The new mode passes 28 success/fault cases, including private serial/epoch/code
mismatches, with exact write bounds and unchanged private record on rejection.
Together with the historical temporary-record mode, **53 tests pass in 0.62
seconds**, with independent deterministic ARM builds. Quiescence remains an
external fixture-owned prerequisite; this change does not create hardware
authority. The option is not enabled in the merged builder yet, and successful
cleanup is not yet connected to a terminal branch into the custom queue loop.
Cancellation cleanup requires its own saved-identity task-record handling.
No firmware packaging, installation or device access occurred.

### Private-event cleanup in the merged image

`--with-live-diagnostics-private-event` enables that mode in the full retained
task-tail profile. The first link exposed eight-byte cleanup-core and twelve-
byte check/route overlaps. In this opt-in profile, the observer now reuses the
existing shared submission validator, shrinking from 460 to 384 bytes. Cleanup
core occupies 316 bytes at 1402d280; checks occupy 312 bytes at 1402e4d4; the
120-byte completion route moves to 1402e60c. Every section remains within the
previous physical regions, with explicit neighbor bounds. Older profiles keep
their placements and validator configuration.

`test_retained_private_event_layout.py` passes in **115.39 seconds**, building
twice and checking binary equality, all-section nonoverlap, retained diagnostics,
completion bookkeeping, capture, and 28 actual linked private-record cleanup
success/fault cases. The task loop and software tail remain 94 and 60 bytes.
The test proves cleanup clears the task-private completion record only after
matched successful retirement; it does not prove hardware quiescence or run a
completion terminal into the next task iteration.

Constructor/stock task hooks, cancellation private-record handling, successful
completion continuation and stale/fault handlers remain open. No image was
packaged or flashed; the running diagnostic firmware remains unchanged.

### Cancellation private-record implementation

The cancellation retirement adapter now supports `TT_TASK_PRIVATE_EVENT` as
an isolated build option. Under its existing task/PRIMASK admission it checks
the constructor-reserved private record against the saved serial, epoch and
IN-completion code before reading controller veto registers. After successful
identity-bound cancellation finish, and under the same guard, it clears that
private record. Mismatches and failed retirement preserve it; no current event
identity is substituted for the saved one.

Independent builds and both historical/private-record ARM matrices pass
**98 tests in 0.72 seconds**. The new 52-case matrix includes present/absent
original-status capture, existing admission/controller/identity failures, and
three private-record mismatches. Failed private identity performs no MMIO
reads. Successful cleanup clears only admitted state and the private record.
External quiescence is still supplied by the fixture, not established here.

This option is not yet enabled for cancellation in the merged builder.
Placement, combined execution and terminal-to-loop continuation remain open.
No device access, image packaging or installation occurred.

### Private cancellation in the retained layout

The new opt-in `--with-live-diagnostics-private-cancel` profile enables
`TT_TASK_PRIVATE_EVENT` in cancellation retirement as well as successful
transfer cleanup. Older profiles retain their previous configuration. The
retirement execution harness now accepts split linked code and symbol-derived
epoch, submission, event and binding addresses, including the shared submission
validator rather than substituting an isolated implementation.

`test_retained_private_cancel_layout.py` builds this profile twice, checks all
binary outputs for equality and all loaded sections for overlap, reruns retained
diagnostics/completion/capture/private-successful-cleanup checks, then executes
52 cancellation cases at the actual linked addresses. Together with the 98
isolated cases, the run passes **99 pytest tests in 114.59 seconds** (the combined
test includes its internal case matrices). No linker bounds were expanded.
Build artifacts are under
`/home/jmainguy/.cache/tt-finish-build.uXpQ9s/tt-ahb-state-probe.jXScJi`.

This closes combined placement/execution for private cancellation cleanup, not
its production caller or terminal-to-loop continuation. External quiescence
remains fixture-supplied; constructor/task hooks, stale/fault handlers and
exclusive producer coverage remain unfinished. The TT was visible as USB
0e41:5064, bus 1 device 101 after the user's cycle report; enumeration alone
does not establish audio health or prove that a reboot occurred. No custom
USB command, image packaging or flashing was performed in this step.

### Successful-cleanup task terminal

`metadata_finish_task_terminal.S` now calls the real six-argument private
transfer cleanup and branches directly to the queue loop only on exact success.
It does not invoke the generic retirement tail, which would reject the cleared
completion record. It checks agreement between the context argument and stock
r4, preserves the task callee-saved registers and incoming SP/LR, aligns the
nested call, and copies the caller's epoch/proof stack arguments unchanged.
Failure transfers to the mandatory fault destination while retaining ownership
when cleanup rejects. The wrapper does not manufacture exclusion authority.

Two independent isolated builds and 56 terminal cases cover 28 success/failure
conditions at both stack alignments, including actual cleanup-entry argument
checks and exact write bounds. Together with existing successful-transfer and
cancellation tests, **207 tests pass in 1.67 seconds**.

The opt-in `--with-live-diagnostics-finish-terminal` profile adds this wrapper
to the private-cancellation retained layout. Initial placement at 1402f840 was
rejected: actual merged `.finish_io` occupies 132 bytes at 1402f7ec, ending at
1402f870, rather than the smaller historical size. Corrected placement is
1402f870..1402f8b8 (72 bytes), before unchanged handoff at 1402f900. Explicit
linker assertions protect both neighbors; no physical bounds were expanded.

`test_retained_finish_terminal_layout.py` passes in **118.03 seconds**: two
byte-identical builds, all-section overlap checks, retained diagnostic,
completion/capture/private cleanup checks, and 56 real merged terminal cases.
The test stops at the resolved next-loop or fault entry; it does not yet execute
the subsequent queue acquisition or provide a production fault handler.
First passing combined build:
`/home/jmainguy/.cache/tt-finish-build.uXpQ9s/tt-ahb-state-probe.6DBBCK`.

Remaining integration includes the production caller that supplies saved
identities and independently established exclusion, connected cleanup-to-next-
claim execution, cancellation terminal, stale/fault handling, constructor and
stock task hooks, and installation/live recovery gates. This is offline code,
not an installable firmware claim. No device commands or flashing occurred.

### Connected cleanup to next queued event

The retained-terminal test now continues the same ARM emulator from the
successful cleanup boundary through the actual merged task loop, task admission
and event pump into the pinned stock dispatch table. It first asserts all
cleanup invariants at the loop entry, then continues without repairing the
queue, private record, ownership or epoch. The next event was already queued
before cleanup. Four connected cases cross both task stack alignments and
matching/mismatched next-event epochs.

The matching case reaches the stock code-1 handler entry at 10012830; the
mismatched case reaches the mandatory stale-handler entry with its claim
intact. Both preserve the queued identity, update head/count exactly once,
retain task registers/SP, restore PRIMASK, and leave the poisoned legacy
mailbox selector/notification untouched. Waiting or signalling with already
queued work is a test failure. Post-cleanup writes are restricted to the
queue and constructor-reserved private record. Handler bodies and real IRQ
interleavings are still outside this test's scope.

Fresh deterministic combined builds plus successful-transfer, terminal and
software-tail regressions pass **124 pytest tests in 118.48 seconds**, including
the combined test's internal retained and four connected cases. This closes
the previously missing successful-cleanup-to-next-claim execution check, not
the production caller or live integration gate.

Cancellation ABI audit: `metadata_cancel_flush_worker.S` supplies status,
context and saved serial/epoch in r0-r3. `tt_metadata_cancel_retire_probe`
additionally requires a caller-owned fifth-argument exclusion proof. The
worker does not currently establish or marshal that proof; binding its
terminal directly to retirement would read unrelated task stack data as
authority. A real exclusion provider and explicit argument handoff remain
necessary. No device access or firmware installation occurred.

### Cancellation reservation and active-writer vetoes

The optional `TT_CANCEL_LEASE_GUARD` cancellation adapter now checks, under
its existing task/PRIMASK guard, that stock EP0 writer count is zero and the
custom reservation belongs to the saved transfer epoch. Lost/failed reservation,
wrong reservation epoch and nonzero/saturated writer count reject retirement
before controller reads. The reservation and writer state remain untouched
on success and failure. This preserves the reservation across cancellation;
it does not authorize its release or replace the independent exclusion proof.

Both historical modes and the guarded private mode pass **160 isolated tests
in 1.06 seconds**. The guarded matrix covers 31 conditions with/without original
completion capture (62 cases), including cancellation after the bus epoch has
advanced while the reservation remains tied to the saved transfer epoch.

`--with-live-diagnostics-cancel-lease` includes the new checks in the retained
finish-terminal profile. Retirement grows to 800 bytes and moves from ec00 to
1402eb40..1402ee60, immediately after the 62-byte worker at 1402eb00 and before
the unchanged resolver at 1402ef10. Neighbor assertions remain mandatory and
no memory region expands. An initial build caught that earlier option parsing
discarded the relocation flag; appending it after option normalization fixes
the build. Older profiles keep their original placement and behavior.

Two fresh builds were produced in `tt-ahb-state-probe.rBtb0j` and
`tt-ahb-state-probe.vGucXu` under the existing cache directory. Combined execution
initially failed because the new test's name-only symbol lookup selected a
local `tt_submission_valid` rather than the exported shared validator. Exported-
symbol lookup fixes the test without changing either firmware build. Running
`verify_cancel_lease` against that pair passes byte equality, full retained
checks, connected cleanup-to-next-event cases and all 62 relocated cancellation
cases in 0.57 seconds. The earlier 117.06-second pytest run was a failure and
is not counted as a passing test run.

Producer coverage and a real source for the fifth-argument proof remain open.
These checks are necessary vetoes, not proof that all DMA/software producers
are excluded. The cancellation worker is still not bound to retirement, and
no image was packaged, flashed or tested on hardware in this step.

### Stock gate-entry bypass scan

`tools/audit_stock_ep0_gate_entries.py` extends the existing direct-call audit
to all halfword candidate starts in pinned primary and secondary payloads,
including short B/Bcc, CBZ/CBNZ and conditional B.W in addition to BL/B.W.
It tests incoming targets across both full gated wrapper bodies, not just
their entry addresses. A separate bytewise literal scan covers those bodies.

For image SHA256
`3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e`,
the only external branch candidates are the five previously classified calls:
100127ce/100127e6 to transmit entry 10011fd8, and
10012e6a/10012f9e/10013204 to receive entry 10011f58. No external candidate
enters a wrapper after its gate. Four internal branch candidates remain
within their respective wrappers. No literal pointer candidate points into
either body. These are reproducible scan findings, not complete reachability
or indirect-call proof.

Eleven branch-decoder cases and the pinned inventory test pass. Combined with
existing actual stock caller, receive-direction, writer-lifetime and stall
tests, **162 tests pass in 2.60 seconds**. The audit explicitly returns
`complete_producer_exclusion: false`: computed/register transfers, constructed
pointers, code outside these payloads, runtime hooks and other controller/DMA
writers remain outside its coverage. This narrows the gate-bypass question but
does not authorize supplying the cancellation proof. No device access or
firmware changes occurred.

### Constructed-address scan follow-up

The gate-entry audit now also records raw Thumb MOVW/MOVT candidates over the
same pinned primary/secondary payloads. It finds 95 MOVW candidates and no
MOVT candidates: no conventional MOVW/MOVT address-building pair appears in
this scan. The decoder is cross-checked against Capstone for 48 combinations
of opcode, register and immediate, including immediate-field boundaries.
Invalid encodings and truncated wide instructions are excluded.

Two MOVW immediates match the low half of the wrapper address ranges:
1000cbf6 and 1000cf44 both load r1=2007. Actual ARM execution through each
immediate sequence reaches the direct helper call at 1000c980 with r1=2007
and r2=b146; neither sequence constructs a wrapper pointer before that call.
This classifies those local sequences only, not all downstream helper behavior.

The expanded audit suite passes **63 tests in 0.35 seconds**. Register-derived
addresses, arithmetic construction, other code/storage regions, runtime
mutation and other controller writers remain unresolved. The report continues
to deny complete producer exclusion. No live commands, firmware changes or
installation occurred.

### Stock bus-reset invalidates descriptor provenance outside wrapper gates

The stock reset routine at 10011914, called from IRQ reset delivery at
100125b6, is an identified writer outside the receive/transmit wrapper gates.
Actual instruction execution with modeled controller acceptance and memset
shows it disables endpoints, waits for PRIME to clear, issues all-endpoint
FLUSH, waits for FLUSH to clear, zeros 0x300 queue-head bytes and 0x180 dTD
bytes, clears 24 bytes of programmed-count state, then rebuilds 12 QH links.

`test_stock_reset_custom_reservation.py` seeds CUSTOM epoch 9 and zero stock
writers before running that routine. Both remain unchanged after the descriptor
and QH rewrite. Thus CUSTOM plus zero writers cannot independently establish
descriptor provenance: reset can destroy the underlying transfer while leaving
those software fields apparently eligible. Existing epoch checks are additional
vetoes, not grounds to ignore this writer or manufacture a proof argument.

Six ARM cases cover incoming PRIMASK 0/1 and modeled completion, stuck PRIME
or stuck FLUSH. The stuck cases do not reach descriptor memset within the
instruction bound; this confirms the stock polling paths lack a software
iteration bound, not a physical timing measurement. Together with existing
reset-registration/delivery tests, **8 tests pass in 0.19 seconds**.

The next required integration is explicit reservation invalidation before
stock reset mutates DMA storage, retaining submission/event/attempt records
for deliberate cleanup. The existing reset intercept revokes reader policy
and observes the setup generation but does not itself change the takeover
reservation. Reset callback effects, subsequent reconstruction and failure
recovery still require connection. No reset command or live access occurred.

### Reset interception revokes the reservation before descriptor mutation

`reader_usb_reset_hook.S` now has opt-in `TT_RESET_LEASE_GUARD` support,
requiring the existing guarded setup-observer mode. Under the same PRIMASK
interval as epoch observation/policy revocation, it changes every nonzero
takeover phase to FAILED before either callback and before stock reset. Idle
stays idle; saved epoch, flush attempts, writer count and surrounding ownership
records are not cleared. Unknown nonzero phases also fail closed. This is
revocation, not permission to retire or reuse a buffer.

Independent isolated ARM builds and 28 cases cross seven phase values, both
incoming masks and both stack alignments. They execute the real patched BL
through the interception code, assert exact write bounds and invalidation
ordering, and verify argument/register/SP/mask preservation even when callback
spies clobber caller-saved registers. The original reset return address is
preserved. Constructor reset remains outside this call-site interception.

Six further cases connect that same hook to actual stock reset instructions.
The reservation is FAILED before every modeled controller write and descriptor
memset, including paths that remain stuck in stock PRIME/FLUSH polling. The
completed path rebuilds all 12 queue-head links without making the reservation
eligible again. Controller acceptance and memset remain modeled; policy/epoch
callbacks are spies, and no physical USB reset is performed.

Together with original reset/delivery regressions, **42 tests pass in 0.69
seconds**. The new option is not yet enabled in the merged builder: combined
placement, real callback integration and post-reset recovery remain necessary.
No firmware was packaged or flashed; Phase 6 remains incomplete.

### Reset revocation in the combined layout

`--with-live-diagnostics-reset-lease` enables the guarded reset hook on top of
the retained cancellation-reservation profile. An eight-byte near trampoline
at 10017bac transfers to a 76-byte hook at 1402ee60..1402eeac, after cancellation
retirement and before the unchanged resolver at 1402ef10. The stock-reset tail
uses a literal PC load to avoid a far-branch thunk clobbering restored r12.
Physical memory bounds and neighboring-section assertions remain unchanged.

Moving the hook body out of near SRAM reduces the payload from 2686 to 2644
bytes; the adjacent flush helper consequently moves to 10017d70. The retained
verifier now checks those exact addresses/sizes for this profile and preserves
the prior expectations for older profiles. No runtime state regions moved.

Builds `tt-ahb-state-probe.tJlpx2` and `tt-ahb-state-probe.mX5LJI` under the
existing cache directory are byte-identical. `verify_reset_lease` passes all
retained diagnostic, completion, capture, cleanup-to-next-event and 62 guarded
cancellation cases, plus 28 reset phase/mask/alignment cases at actual linked
addresses. The callbacks remain spies at their resolved addresses; their body
effects are not claimed by this test. The revised trampoline also passes the
40 isolated reset-hook/stock-reset cases in 0.64 seconds.

This closes combined reset-hook placement and routing, not full reset lifecycle
validation. Real epoch/policy callback execution, post-reset reconstruction,
outstanding-owner cleanup, task fault handling and production exclusion remain
open. No image installation or live device commands occurred.

### Real reset epoch/session/policy callback execution

`test_retained_reset_callbacks.py` loads the actual combined near payload,
reset hook and AHB code. No callback is stubbed: execution traverses both
alignment adapters and the real setup-observation and policy-revocation
functions before stopping at stock reset entry. A 128-case matrix crosses
idle/custom reservation, four epoch values (including exhaustion boundaries),
both entry masks/stack alignments, and pristine/inflight/send-failed/corrupt-
policy-count reader states.

The tests prove reservation revocation precedes both callbacks, nested C calls
are aligned and masked, epoch increment saturates rather than wraps, active
sessions close, valid policy storage is zeroed, and corrupt counts are never
followed. SEND_FAILED remains sticky; burned IDs and timing fields survive;
stale error/value fields clear. Fully zero pristine reader/session/policy stays
unbound. Submission, event, binding and flush-attempt records are preserved,
with exact external-write bounds and argument/SP/LR/mask restoration.

A fresh-build run plus reset regressions passes **43 tests in 61.83 seconds**
(the callback test contains the 128-case matrix). The pristine fixture was then
tightened to zero its unused cookie/policy bytes too; the corrected matrix
passes again against the previously deterministic linked build in 0.39 seconds.
Firmware code did not change in this step.

This closes real callback effects through stock-reset entry, not post-reset
recovery or cancellation of outstanding transfers. The full stock reset body
was exercised with callback spies in the earlier connected test; those scopes
must not be conflated into a single fully connected hardware-lifecycle proof.
No live reset, USB command or installation occurred.

### Connected real callbacks and stock reset reconstruction

The callback harness now resumes the same emulator through the actual stock
reset body after asserting revocation at reset entry. All stock context,
controller and descriptor fixtures are initialized before the hook executes;
no ownership/epoch/policy repair occurs between stages. Actual epoch and policy
callbacks remain active, with only controller progress and stock memset modeled.

Forty-eight connected cases cross both entry masks/stack alignments, four reader
states and complete/stuck-PRIME/stuck-FLUSH behavior. Every controller or DMA
storage write occurs with reservation already revoked. Successful reset clears
all descriptors and rebuilds the 12 queue-head links while preserving the closed
session, burned IDs, revoked policy, saturated/advanced epoch and outstanding
submission/event/binding/flush records. Polling stalls retain the same revoked
state and do not reach descriptor clearing within the instruction limit.

An initial exact-write assertion exposed a missing fixture allowance for the
stock write at 100119fe to controller address 40006148. That specific register
was added to the test's explicit address list; no firmware behavior changed.
The 128 callback cases plus 48 connected cases pass against the saved build.
A fresh-build run and reset regressions pass **43 pytest tests in 56.79 seconds**
(the combined test contains both matrices).

This closes the previously separate callback-to-stock-reset execution check.
It does not implement post-reset reopening, resolve old ownership, execute the
following registered stock reset callback, or prove physical controller
quiescence. Those remain necessary before production recovery and live gates.
No device commands or firmware installation occurred.

### Registered reset callback and audio class phase 14

`test_stock_registered_reset_callback.py` executes pinned instructions from
the IRQ continuation at 100125ba through registered reset callback 100126a0,
dispatcher 10012656, audio class handler 1000c218 and its two real queue-reset
helper calls at 1000bb68. No callback/helper is replaced by a spy. Execution
stops at the IRQ-loop continuation 1001236e; this is not whole-IRQ coverage.

The registered callback clears context bytes +26/+27, sets the halfword +28
to 1, clears +ac/+b0 and writes 10001 at +b4, then synchronously dispatches
phase 14. The audio handler clears eight words in each queue record at
20000f38 and 20000810, preserving their +10/+14 fields, clears object +3a,
+40 and +5c, and restores buffer pointers +30/+34 to 2000d800/2000d400.
It returns handled without priming an endpoint or writing a controller
register on this path. Those buffers are stock audio storage, not new custom
allocation authority.

Twelve cases cover no class callback versus the known audio callback in slot
0 or 7, both entry masks and stack alignments. Exact write bounds, context and
queue contents, SP/mask preservation and unchanged custom SRAM/dTD/ownership
regions are checked. Together with existing reset delivery and class
registration tests, **23 tests pass in 0.26 seconds**.

Other registered handlers, runtime callback-table provenance, continuous
integration from the earlier reset stages and post-reset custom reopening
remain unproved. This test identifies the known audio reset branch; it does
not establish that every possible callback avoids controller writes. No
firmware or device state was changed.

### Registration-to-reset callback chain

The reset callback test now executes the audio initializer's actual instructions
at 1000c4de (including its callback literal) and registrar 10013146 before
entering the IRQ reset continuation. It no longer seeds the audio callback and
object pointers directly. Both first-slot and last-slot cases verify the actual
published pointer, object and incremented count, then execute the registered
callback through the real dispatcher/audio helper path without replacing any
handler. Empty preceding slots remain fixture-owned dispatcher-boundary cases,
not a claim about live table contents.

A pinned primary-plus-secondary BL/B.W scan finds one direct registrar caller,
1000c4e4. The bytewise literal scan finds no pointer into 10013146..1001316a.
These findings identify the known initialization path; computed calls, other
table writers and runtime callback-table provenance are not ruled out.

The strengthened reset chain, inventory and existing registration/delivery
regressions pass **24 tests in 0.34 seconds**. This replaces a fixture assumption
with actual registration execution, without claiming that all possible callbacks
are now enumerated. No firmware or hardware state changed.

### Fixed callback-table diagnostic for future live validation

The installed monitor allowlists do not include the USB callback table.
The old arbitrary-address `memory-read` client is explicitly disabled after
its historical live-disproven v2 path; it was not re-enabled or called.
USB enumeration only confirmed that the TT remains present as 0e41:5064.

An opt-in `TT_CALLBACK_WORD_EXPERIMENT` bridge profile adds command 2e,
request 69/c0, phase 1, exact length 12. CBR1 packet zero reads one byte at
10005ad0 (fixed context 100059c4 +10c); packets 1..8 read callback words at
10005a90..10005aac; packets 9..16 read object words at 10005ab0..10005acc.
Each response contains CBR1 magic, echoed packet index and the zero-extended
byte/raw word. No returned pointer is followed. A corrupt callback count does
not expand the representable read range. Separate packets are not an atomic
table snapshot or proof of callback lifetime.

Two independent direct-bridge builds match. **114 ARM tests pass in 1.45
seconds**, covering every valid field, out-of-range indices, incorrect length,
phase, direction and request, exact read addresses/widths, output canaries and
unchanged output on rejection. Pointer-looking data is copied without any
read through that value. The feature defaults off in the builder and the
shared bridge test fixture. Only offline firmware sources/tests changed.

Native host decoding, diagnostic-image packaging/fit and live installation
remain pending. No new diagnostic request was sent to the device and no image
was flashed. This work enables the missing runtime table check without
relaxing the existing monitor allowlists or using the retired memory bridge.

### Native CBR1 acquisition client

`callback-dump OUTPUT --confirm-callback-word-firmware` now supports the fixed
CBR1 diagnostic. The opt-in check executes before output creation and USB open.
The client requests indices 0..16 exactly once each, validates exact 12-byte
length, CBR1 signature and full echoed index, and requires packet-zero's count
to fit a byte. Counts above eight are retained as observations and reported as
outside table capacity; they never control allocation or request bounds. Raw
callback/object words are not dereferenced or treated as verified bindings.

The output is 68 bytes: little-endian count, eight callback words, eight object
words. Creation refuses an existing file; successful acquisition syncs and
rereads the file and prints its SHA256. Output is explicitly non-atomic and
does not authorize bindings. Transport/malformed responses stop acquisition
without retry. As with existing dump commands, a failed acquisition after file
creation can leave an empty file, never a claimed complete dump.

Decoder/order/failure tests pass, and `cargo test --offline` passes 67 unit
tests plus 15 integration tests. A real CLI invocation without the confirmation
flag rejects with the expected error before creating its output file; absence
of that file was checked. No CBR1 transfer was sent: the corresponding firmware
is not installed. Packaging and live validation remain next.

### Packaged CBR1 diagnostic candidate after user power cycle

The conservative diagnostic builder now accepts `--with-callback-word`, with
the option explicitly disabled during accepted-baseline reproduction. Two
independent builds in `evidence/derived/firmware/phase6/callback-monitor-candidate-20260831`
match. MainCode SHA256 is
`69be6ac8aeb03aca4d68901f6fc784a21a2fe3edd59a573ba0e6d97e6150f725`;
TMF SHA256 is
`87f91ad5e40ba7578f89458bcbab064f20c3bda8c6aa6f29b51898d67bceeb7b`.
Decoded image remains 222840 bytes; near code grows 56 bytes to 2362,
leaving 938 bytes. Initialized bridge state remains 548 bytes at 200020a4,
and the monitor remains 492 bytes at 200022c8. No experimental lifecycle,
task-hook, reset-lease or private SPIFI sections are included.

Packaged CBR1 execution covers the same 114 accepted/rejected packet cases as
the isolated bridge, loading the actual image elements. The initial overly
strict monitor-byte comparison caught two expected linker relocations: only
byte offsets 474 and 484 differ, updating the existing MOVW veneers to
tt_crc_update=10017b8c and copy_from_volatile=10017bb8 (Thumb entries +1).
The test now asserts those exact differences and targets, not a broad waiver.
Dispatcher hook and initialized state are byte-identical to the installed
AHB-monitor image. Update/rollback regression targets that installed b9ae485d
image, not the builder's older generic rollback artifact.

After the user's reported cycle, enumeration showed bus 001 device 101,
0e41:5064. Existing read-only commands returned CPUID 412fc231,
AIRCR fa050000, SHCSR/IPSR zero; bridge idle, error zero, total length,
next packet and payload CRC zero. No software reset, CBR1 request, flash or
SD-card write was performed. Installation/live CBR1 acceptance and physical
recovery/rollback remain unproven; Phase 6 is not complete.

The packaged-candidate, isolated CBR1 and installed-monitor regressions finish
with **121 tests passing in 90.66 seconds**, including modeled staged writes,
commit failure/retry and restoration of the current runtime image. These are
emulated SD operations, not physical rollback validation.

The preinstall physical backup is 223352 bytes, SHA256
32091a6eba958272e8d5e8f0ec73d06b1b72d2274b5f700c90b39aafb4919b46;
its independently validated inner image was saved as
`current-runtime-rollback.bin` (222840 bytes, b9ae485d...7e7fe4c). TT playback
and capture were closed, health clean and bridge idle. USB staging physically
reread candidate envelope SHA256
efbb164a2d791f534ea97b6fd423ccf068d2f7578d7da93781d80dc6dee99f00
while reporting `active_slot_changed=false`. Commit then physically reread the
same active SHA and reported verified. This only stores the image for next
boot: the still-running old firmware was not sent CBR1. A normal power cycle,
then pinned image/code/CBR1/audio checks, remain required.

### CBR1 postboot acceptance prepared

Release client rebuilt successfully with CBR1, SHA256
62f1a03d90898bfd5fdcae9524ec46e3af4be632d22b0963ef48b6b0624d0f40.
`validate_service_audio_smoke.py --callback` pins this client and the committed
image/envelope, rejects the preboot USB1/101 session and non-idle bridge,
checks exact live AHB code, and records callback words before/during/after the
existing 20-second discarded-PCM duplex test. Counts above eight remain raw
observations, not expanded reads or validated bindings. Pointers are never
followed; separate records are non-atomic. Existing historical profiles retain
their earlier pins. This profile does not claim analog/Bluetooth acceptance,
physical recovery, stock rollback or completion of Phase 6.

Acceptance guard/decoder tests pass **13 tests in 0.12 seconds**; native tests
pass **67 unit plus 15 integration tests**. An actual preboot run preserved a
failure report under `callback-preboot-rejection-20260831`, rejecting USB1/101
after only bridge-status, before backup, CBR1 or PCM activity. Bridge remains
committed state3/error0, length223352, next packet3490, CRC96e646dc. This is an
expected preboot guard rejection, not a failure of executing CBR1 firmware.
No second flash or software reset occurred. Normal power cycle still pending.

### CBR1 accepted on normal boot USB1/102

Subsequent live enumeration showed USB1/102 and idle/error0, resolving the
restart prerequisite. The pinned `--callback` acceptance completed successfully;
authoritative report and binaries are in
`evidence/derived/firmware/phase6/callback-boot102-20260831/`.
Physical envelope SHA matches efbb164a...dee99f00. The exact 492-byte live
monitor matches the packaged image before/after; complete 8028-byte AHB dumps
are identical, SHA256
abb45090fb46153e2e2cbc9d9f6bcdbe783ea33126dd1e80cdddbda658b7e2e1.

All three CBR1 observations (before/during/after duplex) are identical, SHA256
5a7250935bcc74d3e8bc6cd179f070219e90ce19687146f14f41a28bfa65240a:
count1, callback slot0=1000c219, object slot0=10005614, other slots zero.
This matches the recovered audio-class registration entry. It establishes the
sampled live pairing, not atomicity, all possible table writers, callback
lifetime, DMA quiescence or authority to dereference/write the object.

Stereo48-kHz S32_LE playback PID1326734 and capture PID1326735 ran for20s,
both exited0 with no reported XRUN; PCM was discarded and both streams closed.
Four architectural health checks were clean, bridge idle and USB unchanged.
SWV1 remained SHA7f8fb2d3...cf40c. No firmware writes or resets occurred during
validation. Analog/Bluetooth acceptance, long-duration testing and physical
recovery/rollback for this exact image remain unverified.

The actual-registration/reset/audio-path ARM test now includes the observed
slot/object pairing, with acquisition hashes checked, alongside its earlier
synthetic dispatcher boundary cases. It still executes the actual initializer,
registrar, dispatcher and audio reset helper, with guarded writes and preserved
custom state. Combined reset and acceptance regression: **30 passed in0.33s**.
This narrows the runtime callback-inventory uncertainty; it does not close
the remaining task-lifecycle, cancellation-provenance or Phase6 gates.

### Connected reset through the observed audio callback

`test_retained_reset_callbacks.py` now continues the SAME emulated machine
from the real retained reset interceptor, through both actual revocation
callbacks, stock reset body, IRQ continuation, registered dispatcher and audio
reset helper. Before reset begins, the real stock initializer/registrar installs
the hash-checked live pairing (slot0, callback1000c219, object10005614).
No registers or ownership state are repaired between these stages.

Sixteen added connected cases cover both initial PRIMASK values, both stack
alignments, and pristine/inflight/send-failed/corrupt-policy-count scenarios.
They assert phase14 delivery to the observed object, expected queue clearing
and audio-buffer assignment, preserved custom state, saved stack/mask and
return to the IRQ continuation. Writes during the registered callback are
restricted to its documented context/object/queue fields; MMIO writes there
are rejected. The existing128 revocation and48 stock-reset cases remain.
Fresh full candidate build and all192 internal cases pass in60.55s (one pytest
test). Firmware source and hardware state were not changed.

This closes the former split-harness gap for this bounded reset path, not
post-reset session reopening or cancellation authorization. Controller progress
and memset remain modeled; the run stops before subsequent IRQ processing.
Independent no-reprime/DMA provenance and the real cancellation terminal are
still required before installing the experimental lifecycle implementation.

### Separate endpoint-NAK callback dispatch scope

Cancellation-terminal review confirms that flush DONE is still insufficient
to synthesize the fifth retirement argument. The IRQ also contains a separate
endpoint-NAK dispatch path, distinct from the CBR1 class table. Literal100125a0
resolves to table10008c60; literal100125a4 resolves to USB0 base40006000.
Actual instructions100123a8..100124f6 read ENDPTNAK at+178 and its enable mask
at+17c, intersect them, dispatch enabled callbacks and acknowledge the selected
bits at+178. Callback slot = 2*endpoint+direction for endpoints0..5:
pointer at table+40+slot*4, argument at table+70+slot*4, context at table+b0.
OUT passes event4; IN passes event5. EP0 callback locations are10008ca0/a4,
argument locations10008cd0/d4, context10008d10.

The new exact-instruction test covers36 cases (six endpoints, two directions,
present/absent/masked callbacks), checking arguments, acknowledgement and
return to IRQ status processing. It passes in0.20s. Callback bodies/controller
progress are modeled; the test preserves synthetic lease bytes but does not
prove those callbacks cannot re-prime. The initial test import and truncated
literal-loading failures were fixture errors, corrected before this passing run.

This table lies outside CBR1's fixed class-table reads and below the monitor's
primary allowlist. The observed single class callback therefore does not
inventory endpoint-NAK callbacks. Recover their registration/targets and EP0
producer effects before using callback coverage as exclusion evidence.
No arbitrary reads, new diagnostic requests, firmware changes or resets were
performed in this audit. The cancellation terminal remains unbound rather
than consuming unrelated stack data as proof.

### EP0 NAK registrations and deferred task notification

Recovered registrar1001311c calls endpoint-index helper10013078, rejects
indices above11, and stores callback/argument at table+40/+70 plus index*4.
The pinned primary/secondary direct BL/B.W scan finds six callers:
1000c4f0,1000c4fc (audio initializer),1001303a,10013046 (EP0 task startup),
100132d0,10013306 (other endpoint setup). A bytewise literal scan finds no
pointer into the registrar body; neither scan excludes computed calls.

At the successful task-creation boundary, EP0 startup10013032..1001304a
registers OUT0 and IN0 with callback100126c5 and argument0. The actual callback
100126c4..100126e0 checks the stock mailbox busy flag. If clear, it stores the
event selector, marks busy and calls the stock signal wrapper1008446e; if
already nonzero, it returns without replacing the mailbox. It contains no
direct descriptor or controller writes. This is deferred work, not a proof
that the awakened task cannot prime another transfer.

Twelve new connected ARM cases execute both real registrations, actual NAK
dispatch and the actual EP0 callback, crossing directions, initial busy values
0/1/deadbeef and both PRIMASK values. Only the signal leaf is modeled. They
assert exact mailbox changes, context/event delivery, preserved custom lease,
stack/mask and NAK acknowledgement. Alongside36 dispatcher boundary cases and
the direct inventory test, **49 tests pass in0.32s**. Task creation itself and
the awakened task body are outside this bounded execution.

Next exclusion question: follow task events4/5 through their stock dispatch
and the experimental task path. Static registrations alone do not establish
the live NAK table, and CBR1 does not expose it. No firmware changes, new USB
requests, software reset or physical interaction occurred in this step.

### Deferred NAK task events4/5 traced to receive admission

The stock task jump table sends event4 to10012e1c and event5 directly to
10012f64 (legacy mailbox cleanup tail). Event4 calls the class dispatcher with
phase4; the observed audio callback returns unhandled. For vendor request
types, the optional table+34 callback receives phase4 next; any nonzero return
suppresses fallback. Otherwise10012e6a calls receive wrapper10011f58 with
endpoint0 and ctx+118 as buffer. Host-to-device requests use ctx+11c's halfword
length; device-to-host requests use zero length. Event4 is therefore a concrete
deferred EP0 OUT submission route, despite its IRQ callback only signaling.

`test_stock_nak_task_handlers.py` executes the actual task jump table, handler,
class registrar and class callback with the pinned live pairing. Vendor and
receive leaves are modeled. Forty-eight cases cross events4/5, all eight
direction/type combinations and vendor results0/1/2. Exact arguments,
suppression and unchanged non-stack state pass **48 tests in0.23s**. Execution
stops at the cleanup-tail entry; it does not authorize that legacy tail for
custom claims or prove the actual vendor handler cannot submit work.

Next connect this deferred receive path to the experimental reservation gate,
preserving ownership on rejected submissions. No live traffic, firmware
changes or resets occurred. Cancellation and Phase6 gates remain open.

### Deferred NAK receive connected to actual reservation veto

The task-handler harness now replaces its modeled receive leaf with the real
stock wrapper entry, patched BL, near veneer and linked owner gate. Twenty
cases cross request direction, initial interrupt mask, and reservation states
1/2/3/4/ffffffff. Each returns from the actual gate into the stock task handler
and reaches the cleanup-tail boundary without entering descriptor mutation.
Reservation bytes, submission records and preexisting writer count7 remain
unchanged. Stack and initial PRIMASK are restored.

Four unreserved control cases reach the stock body with its actual24-byte
entry frame and writer count incremented7->8 under PRIMASK. They stop before
descriptor mutation; no successful DMA or later writer-release claim is made.
The combined NAK registration/dispatch/task/gate regressions pass **121 tests
in2.00s**. Gate builds reproduce twice via the existing isolated fixture.

This closes the local deferred event4 admission-veto path. It is not a global
no-reprime proof: actual vendor callbacks, other producer paths, deployment of
all patches and hardware quiescence remain separate obligations. The legacy
cleanup tail is deliberately not executed or authorized for custom events.
No hardware commands or firmware changes occurred during this work.

### Actual vendor phase4 path connected to reservation gate

The NAK task harness now optionally executes the actual vendor registrar
10013108, which installs fixed callback10012f71 at table+34, and the callback
body itself. Phase4 does not call the request1 function pointer at table+38.
For host-to-device requests it updates ctx+118 to ctx+2a and ctx+11c to setup
wLength (ctx+12e), then calls receive at10012f9e. Device-to-host requests use
the existing buffer with zero length. Both directions target EP0 OUT.

After receive returns, the vendor callback unconditionally returns1. Thus a
gate denial still appears handled to the stock task; it suppresses fallback,
but does not by itself preserve the event through the legacy mailbox tail.
Custom private-event retention/tail handling remains mandatory.

Twenty-four connected cases cross direction, reservation0/1/2/3/4/ffffffff
and both masks; four additional cases exercise actual vendor delivery versus
event5 without the gate. Reserved cases return through the actual callback
to the task tail boundary without descriptor mutation; unreserved cases reach
the stock body with the expected48-byte combined entry frames. Only the two
documented context fields may change before gate rejection. Lease, writer
count and submission records remain intact on rejection. The request1 target
is poisoned so accidental invocation fails. **100 task-handler tests pass in
1.84s**, retaining the earlier modeled-vendor boundary cases.

This closes the known vendor phase4 receive-producer branch locally, not
global producer exclusion, actual task-tail deployment or DMA-quiescence
proof. No device access, firmware modifications or reset occurred.

### Rejected NAK event through the custom software tail

Eight new connected cases continue the same emulator from actual task event4,
class/vendor handling and receive-gate denial into the actual experimental
software tail and retirement guard. The handoff is explicit at10012f64; this
is not evidence that the stock tail patch or task constructor is installed.
Fixtures reserve the private record before dispatch, with NAK event serial7
active and cancellation completion serial8/code3 already queued.

For matching identities, only active event4 and its private copy are cleared;
queued completion bytes, serial/head/count metadata, submission records,
custom reservation and writer count remain unchanged. A mismatched private
serial routes to the fault boundary with both records retained. The poisoned
legacy mailbox selector and busy flag are never cleared. Both request
directions and standard/vendor paths are covered; vendor execution is real.
The full task-handler suite passes **108 tests in2.10s**.

This refines the prior retention statement: a completed software NAK claim
need not remain active forever after receive rejection. It may be retired
without losing the separately queued cancellation event or releasing DMA
ownership. Fault-handler bodies, constructor/tail deployment and independent
cancellation-quiescence proof remain unresolved. No hardware operation or
firmware change was performed.

### Offline constructor/loop/tail hook records

`build_task_lifecycle_hooks.py` now produces three checked patch records in
memory, not a packaged or installable image. It requires the pinned stock
image and exact original bytes. Constructor literal10013068 selects the frame
wrapper's Thumb entry. Loop entry1001280c replaces the entire6-byte LDR/BL pair
with a near B.W plus NOP. Tail10012f64 replaces8 bytes with LDR.W PC plus a
Thumb literal: the SPIFI task tail is outside direct B.W reach. No half
instruction is left behind and no scratch register is clobbered by that jump.

Four tests pass in0.10s. Actual constructor instructions deliver the new task
entry to the stock create-task call while preserving priority0x50, stack0x300
and context argument. Actual patched loop/tail instructions reach their
designated boundaries with r0-r4/r12/LR/SP unchanged. Out-of-range/odd branches,
bad source hash and out-of-region destinations reject. Handler bodies are
not executed by these transport tests; supplied destination addresses are
bounded examples, not verified current combined symbols or placement proof.

Next integrate these records with symbol-resolved combined code and constructor
frame execution. Fault/stale/cancellation terminals, stack bounds, section
delivery and live/recovery gates still preclude deployment. No TT access or
firmware write occurred.

### Combined-symbol constructor/frame/loop/tail execution

`test_retained_task_hooks.py` resolves hook destinations and section addresses
from a fresh reset-lease combined ELF, not example addresses. It overlays the
checked stock hook records in the emulator and enters the constructor-selected
frame wrapper using the documented RTOS task-start boundary. The actual wrapper
reserves16 bytes, the original task prologue establishes its64-byte frame, and
the patched loop enters actual task admission and event acquisition.

With queued event5 then event4, execution traverses the actual patched common
tail, retires event5 and acquires event4 without state repair. At its handler
boundary SP is10004e1c, private record10004e5c contains the second claim, the
wrapper's saved LR at10004e68 is intact, and legacy mailbox fields remain
poisoned/unchanged. Stale, wrong-task and masked-entry cases stop at their
required handlers with the corresponding claims preserved. Four cases pass.

The fresh-build pytest initially failed because the emulator omitted the USB
RAM page holding event_retire_guard at2000da68. Adding precisely that mapped
page corrected the fixture; all four current cases then passed against the
same unchanged ELF in `tt-ahb-state-probe.Rjju6x` (0.11s direct invocation).
The failed59.67s run is not counted as a passing test run. No firmware bytes
were rebuilt to accommodate the fixture fix.

These are now connected hook-overlay executions, not hardware installation,
RTOS creation, full stack-depth or section-delivery proof. Fault/stale and
cancellation terminal bodies remain unresolved. No TT commands or writes
were issued.
