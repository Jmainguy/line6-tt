# Reply interception: ordering and representation

## Submission-to-kick orchestration linked offline

`tt_probe_submit_and_kick()` now calls the fixed submission adapter, returning
immediately for any outcome except PUBLISHED=16. For that outcome it enters
a second saved-PRIMASK interval, rechecks binding/state, and invokes stock
`1000a1e8(stream=10003f7c, r1=0)`. Stock r1=0 selects current queued bytes
without the threshold-delay branch, then delegates to its existing coalesced
work scheduling. If readiness was lost in the gap, the wrapper instead
revokes policy. Both paths restore the saved mask and still return 16:
publication already happened, so a retryable error would risk retransmission.
Result polling distinguishes a later disconnect from a completed response.

The second exclusion is necessary because `1000a1e8` changes scheduling
fields without acquiring its own lock. Its queue primitive has nested stock
critical sections. This relies on the existing privilege/NMI and intact queue/
task-list assumptions and does not establish a measured USB wall-clock bound.
The gap can still contain a complete close/reopen; all such lifecycle paths
must invalidate policy and exclude stale transport work before installation.
The wrapper does not call the blocking writer, wait for DSP completion, create
a work item, or retry BUSY. Stock scheduling remains coalesced, not proof that
the requested frame has reached the DSP.

The wrapper is 68 bytes at `10017d94`, with a 16-byte frame. Its submission
branch adds that to the 40-byte submission frame; stock kick call-chain stack
must be accounted separately. Near code totals 2906 bytes (394 free), second
code/state stay 1636/800. Build `/tmp/tt-ahb-state-probe.RpiiHA` near SHA-256:
`b77da7a68ad89b27b3e7177ed35da720a5ebf35484c1f13549c45dede6a64f53`.
Tests decode all three call targets and the non-PUBLISHED early-return branch,
and verify deterministic sections and mask restoration. This is linked offline
orchestration, not a USB-dispatched or live-validated reader. Policy remains
empty and no firmware/device operation occurred.

## Protected exact-request result snapshot

`tt-read-snapshot.h` implements an internal 16-byte result record containing
phase, request ID, signed error and scalar bits. Only a matching diagnostic ID
can poll it. Wrong IDs/corrupt phases leave state/output untouched; matching
polls expire pending requests at their deadline. Non-complete states return
zero error/value, and completed errors return no scalar. Repeated reads do
not consume the result, reset IDs or re-enable policy. The native tests cover
all phases, stale-field suppression, mismatched IDs, wrap/exact deadline and
repeatability under UBSan. This is not yet the USB wire layout.

`tt_probe_result(id, internal_output)` wraps it with shared PRIMASK exclusion
and the stock clock. Its 120-byte body is placed in the near code region at
`10017d1c`, using a 20-byte frame with no calls. The combined build now uses
2838 near bytes (462 free), while second-bank code remains 1636 (108 free)
and AHB state 800. Build `/tmp/tt-ahb-state-probe.HH3wZS` near-code SHA-256:
`970c02675f0d09ad74fb148dbe0e21fb5d06d7a69bca41a5d632717528135895`.
Second-bank and state hashes remain those of the model-hook build.

The output pointer must be trusted, aligned, disjoint internal storage, never
USB request data. A future dispatcher must arrange bounded polling and encode
this snapshot after leaving exclusion. There is still no automatically
scheduled timeout service, actual USB command binding, enabled live policy,
or connected transmit kick. No installation/live gate changed.

## Model replacement entry invalidates policy offline

`reader_model_hook_probe.S` patches the four-byte prologue at `10082bd4`.
The trampoline at `10089f74` saves r0-r3/r12/LR, reads the original object's
first word (the context stock itself reads at entry), and revokes only for
DSP context `10003f60`. It restores registers, replays the exact original
40-byte register-save prologue, then resumes at `10082bd8`. Stock immediately
reloads the context and subsequently compares it before branching, so hook
condition flags are not consumed by the resumed path.

This invalidates before source resolution, request registration, and the
`10082020` child teardown, including attempts that later fail. It deliberately
does not re-enable policy after a failed or successful replacement. The stock
model change proceeds unchanged. Other contexts skip reader revocation.
Extra hook/helper stack is 32 bytes before stock prologue/exception use.
Tests pin entry bytes, context filter, saved-register restoration, helper BL,
replayed prologue and exact resume branch. These are not CPU execution tests.

Second-bank code is now 1636 bytes (108 free), ending at `10089f94`; state
and near code are unchanged. Artifact `/tmp/tt-ahb-state-probe.TH1DC5` hash:
`f77c0f7af1c806d639c2a9d9bc5ea2d2fa12d28f8ab04b2bbb5aeeef820dd224`.
This covers the model-replacement entry path, not every possible object free
or direct binding overwrite. Remaining lifetime coverage, privilege/stack,
actual policy enabling, kick and end-to-end/live gates still apply. Nothing
was packaged, installed or sent to the TT.

## Binding-clear hook included offline

`reader_close_hook_probe.S` redirects the four bytes at `100829d6` into a
new combined-build trampoline at `10089f54`. It saves r0-r3/r12/LR (24 bytes),
checks original r0 against DSP **proxy** `10003f70`, and only for that instance
calls the existing serialized policy revocation helper. It restores registers,
replays original `movs r3,#0; str r3,[r0,#4]`, and resumes at `100829da`.
Other proxies branch directly to restore/replay without touching reader state.
The original return-value move and BX LR remain stock. Tests pin displaced
bytes, filter/skip branch, call target, stack save/restore and resume target.

Revocation is terminal before stock clears the binding, so after its critical
section restores interrupts, preparation/submission/late completion still
cannot revive the request. The hook does not hold interrupts disabled across
stock close/drain. Additional stack is 24+8=32 bytes before exceptions. It
does not cancel an already published DSP command or prove the transport drained.

This closes the specific `10082a96 -> 100829d6 -> stream close` path in the
offline candidate, not all invalidation paths: model replacement and direct
binding overwrite/reopen must still be covered, and no new epoch is enabled.
The constant address check also does not establish privileged execution or
available stock caller stack. Those installation gates remain open.

Combined second-bank code is 1604 bytes (140 free), near code 2718, AHB state
800. Artifact `/tmp/tt-ahb-state-probe.LYE92C` second-bank SHA-256:
`ea2f851a3c5c11efe18bc1d773b06f689f34885adb597b1709c72cd0e24e2453`.
The separate four-byte `close_patch.bin` is extracted for verification only;
no image was packaged or written to the device.

## Submission uses fixed transport binding and readiness

The serialized `tt_probe_policy_submit(void)` now takes no arguments. Within
saved-PRIMASK exclusion it reads proxy binding `10003f74`, requires exactly
the embedded DSP stream `10003f7c`, then requires stream state `10004138`
(stream+1bc) equal to 3. It never follows the binding as an arbitrary pointer.
It supplies fixed TX metadata `10003fcc`, storage `10008a0c`, and its owned
prepared frame to the bounded ring/lifecycle logic. A failed readiness check
takes the existing terminal disconnect path before ring access.

Raw stock evidence: `100829be` installs proxy+4, `100829d6` clears it;
writer `1000a34a` reads stream+1bc and calls `1000a2c6`. The latter's
SUB/RSB/ADC sequence returns one exactly for state 3. These are pinned by
`tests/test_reader_transport_binding.py`; the predicate export is
`stream-ready-predicate-raw.txt`. This is a current-readiness test, NOT an
epoch check: a close/reopen between observations could restore both values.
The pending lifetime-invalidation hooks remain mandatory.

Combined code is 1570 bytes (174 free), state remains 800 bytes, and
submission stack decreases to 40 bytes. Interception moves to `10089f2c`.
Artifact `/tmp/tt-ahb-state-probe.s3U1I7` second-bank SHA-256:
`16de506bab9c59bf0a1051eaef7dd3f7198f9e470cff2b471d84e70c127df8a4`.
No policy is enabled, no stock kick is connected, and no live request or
firmware installation was attempted. Caller-pointer removal narrows the
interface but does not complete USB dispatch, result polling or live gates.

## Prepared frame belongs to the reader

The serialized wrapper now owns a static 16-byte `.prepared_frame` at
`200023b4`, explicitly included as initialized data after the policy table.
`tt_probe_policy_prepare(timeout, selector)` has no output pointer;
`tt_probe_policy_submit(live, meta, storage)` has no caller-supplied frame
or timestamp. Both use the same owner-only buffer. Thus BUSY retries retain
the prepared bytes without borrowing a caller's stack or allowing a different
frame to be substituted. Non-secret bytes are left in place after revocation;
the terminal lifecycle prevents publication, and a new epoch remains forbidden.

This variant now uses 800 initialized AHB bytes and 1578 second-bank code
bytes, ending at `10089f5a` with 166 free. Preparation's stack frame decreases
to 64 bytes; submission remains 48. Near code stays 2718 bytes (582 free).
Interception moves to `10089f34`, checked by decoded branches. The layout
test verifies the buffer is a LOCAL 16-byte symbol and both wrapper bodies
contain its fixed address. Native tests cover failed re-preparation leaving
the pending frame intact, BUSY then successful retry of exact original bytes,
and rejection of a second publication after INFLIGHT.

Artifact `/tmp/tt-ahb-state-probe.GrRXPC`: second-bank SHA-256
`ec8c266b8dcd3d2f15db07179af15bae70365087b83b44491796e74eb9276eb0`;
initialized-state SHA-256
`a89223b5b16622b35830a9d042aadeb9e6ec55f8774310b193f515749e661b0a`.
The low-level test functions still accept ring objects and a live flag; those
must become verified internal bindings before USB dispatch is connected.
Policy mutation while a request exists remains forbidden except through
terminal revocation. No firmware was packaged or device accessed.

## Policy preparation transaction replaces separate encoding

The serialized variant now exposes `tt_probe_policy_prepare(out, timeout,
selector)` instead of a standalone encode operation. Under the shared
PRIMASK exclusion it samples the stock clock and calls
`tt_read_prepare_policy`: derive the next partitioned ID, validate lifecycle
and timeout, encode the selected internal policy entry, then commit the
prepared lifecycle and output. Rejection preserves both state and output.
No ID is consumed by a rejected operation; every successfully prepared ID
remains burned even if later revoked or timed out. The default empty policy
still denies all requests.

Actual-C tests cover all lifecycle phases, invalid timeout/policy/selector,
ID exhaustion, exact encoded bytes, and revocation between preparation and
submission (rejects before touching ring storage). This transaction assumes
valid disjoint internal buffers and the already documented global ID epoch;
it does not prove live binding identity or install lifetime hooks.

Combined code is 1574 bytes, ending at `10089f56`, with 170 second-bank bytes
free. Near code/state remain unchanged. Preparation is 252 bytes with a
68-byte static stack frame; submission/revocation remain 48/8 stack bytes.
Artifact `/tmp/tt-ahb-state-probe.nhUxoP` second-bank SHA-256:
`6d52cc21b251e281f4a1766017407fc29d346ff46718cf9544c290825ae55cfe`.
The linker moves interception to `10089f30`, checked by decoded branches.
Standalone lifecycle sizing wrappers are still not protected public APIs.
Persistent ownership of the prepared frame, actual USB dispatch, result/poll
access, transmit kick, binding lifetime, stack and installation gates remain.

## Submission and revocation share the offline exclusion

The `--with-reply-hook` variant now compiles policy encoding, revocation and
submission with `TT_SERIALIZED_READER`. All use `tt-reader-critical.h`, also
used by reply dispatch: save PRIMASK, disable interrupts, DMB before restoring
the exact saved mask. Submission ignores the legacy sizing ABI's supplied
`now` and samples the same stock counter inside exclusion; ring publication
and transition to INFLIGHT remain in that interval. It returns before the
required stock transmit kick, which is still not connected.

Second-bank code is now 1458 bytes, ending at `10089ee2` with 286 free.
Near code/state are unchanged. Encoding/revocation/submission frames are
36/8/48 bytes; submission calls only an internal zero-stack poll routine.
The helper remains 40 bytes of stack and the assembly hook 24. The receive
hook relocates to `10089ebc`; tests decode entry and exit destinations.
Artifact `/tmp/tt-ahb-state-probe.uVDEOX` second-bank SHA-256:
`42a8a9301e403ee47f12aad2a41ecf53e675e378c94380e516aaba67543b44f9`.

This does not yet close all races: standalone lifecycle sizing wrappers still
require external serialization, encode/preparation need an epoch-consistent
transaction, policy lifetime hooks are not installed, and the submission's
live flag still requires a proven source. The default policy count remains
zero. These are offline components, not a working USB property reader.
The nine previous layout variants retain their original behavior and sizes.

## Real helper connected in the combined offline build

`build_ahb_state_probe.sh --with-reply-hook` now links the assembly redirect
with `reply_dispatch_arm_probe.c`: saved-PRIMASK exclusion, stock raw-tick
sampling and the bounded borrowed reply adapter. The stand-in is excluded
with `TT_REAL_REPLY_HELPER`. The linker places the hook at `10089e78`, after
the relocated ID trampoline, so it does not reuse an overlapping old address.
The entry patch at `10082fe8` reaches that hook; its BL reaches the actual
helper at `10089a1c`; stock and owned exits still reach `10082fec`/`1008301c`.

The second bank uses 1390 bytes, leaving 354; the helper uses 40 stack bytes
and the hook adds 24. State remains 784 initialized bytes. Build artifact
`/tmp/tt-ahb-state-probe.wxGfU5` has second-bank SHA-256
`c4dfe0832b458c658205344e07ec5d93c71376f79a59d774bf114fa65cb45a37`.
The deterministic integration test checks sections, decoded branches, saved
interrupt-mask restoration, no helper calls, and no unresolved relocations.

This supersedes the pass-through-only limitation below for this new variant,
not for the isolated skeleton. See `PHASE6-STOCK-CLOCK.md` for clock evidence.
Submission/poll/lifetime adapters still need matching serialization and clock
units, and ID coverage, memory/stack ownership, loader delivery and live gates
remain open. It is not an installable or functioning end-to-end reader yet.

## Bounded borrowed-buffer adapter implemented offline

`firmware/tt-borrowed-reply.h` implements the logic needed between the hook
and lifecycle without copying the entire 512-byte receive buffer. It copies
the 16-byte normalized record locally, filters the pinned context and ID
partition, and for a matching scalar success copies exactly four payload
bytes. Negative errors read no payload and ignore its pointer/capacity fields.
No borrowed address survives return. Unknown diagnostic IDs are consumed
without following their payload; stock IDs retain the stock route.

For success this adapter deliberately requires the specific dispatcher
contract: caller capacity 512, record capacity 512, and record pointer equal
to the original stack-buffer base, with no 32-bit extent wrap. Stock
`10082f94..10082f9c` initializes those fields; the inspected normalizer
`10082666` changes ID/status and reads into the supplied buffer without
rewriting its base/capacity. A record carrying status 1 is rejected because
normalized scalar size is four bytes, not the wire count. The adapter does
not dereference the record pointer even after checking its numeric value.

The caller still must prove complete successful receive, coherent valid
borrowed storage, global partition, clock provenance, and serialization.
The context check precedes record access. This function is not yet wired
into the assembly helper; that helper remains pass-through until ARM
clock/critical-section integration is added. No installation is authorized.

Actual-C tests cover context/ID pass-through, unknown owned IDs, wrong status,
base/capacity mismatch, scalar copy without retention, INT32_MIN error with
no payload, and deadline expiration. Three targeted adapter/router/hook
tests pass under the existing UBSan test setup. No live receive, recording,
firmware packaging or device write occurred.

## Linked interception skeleton

`tests/reply_hook_abi_probe.S` now assembles a four-byte entry redirect at
`10082fe8` and an isolated 42-byte skeleton at `10089e5c` (including a
four-byte pass-through stand-in). It saves r0-r3/r12/LR in a 24-byte aligned
frame and supplies a helper with r0=context, r1=record, r2=original SP,
r3=512. Raw stock instructions establish original SP as the receive-buffer
base; do not instead trust the record's pointer as a new arbitrary read target.

Only helper result zero selects stock dispatch. That path restores registers,
replays displaced `mov r0,r6; mov r1,r7`, then branches to `10082fec`, before
the original callback-head load and pending completion. Nonzero results restore
registers and branch to stock successful cleanup `1008301c`; that code restores
SP from r4 and returns 1. Thus an owned malformed/late reply can be consumed
without invoking either stock pending completion or callbacks. The existing
ID-zero notification branch does not enter this patch site.

The actual skeleton helper ALWAYS returns zero. It is explicitly not an
ownership classifier or installed reply hook. Replacing it requires verified
global ID partition, context identity, clock sampling, serialized lifecycle
access and coherent bounded payload handling. The existing router accepts
owned copies; borrowing stock receive storage here requires a separate lifetime
argument and must never retain its pointers after return. Twenty-four bytes is
hook overhead only; parser, helper and interrupt stack use are additional.

`test_reply_hook_abi.py` links the fragment, decodes entry/resume/cleanup
branch destinations, checks save/restore and argument setup, and pins stock
buffer/cleanup/displaced bytes against the image hash. Together with the
actual-C router test, two tests pass. They are not CPU execution or a completed
combined-reader build. No firmware image or device state was changed.

Offline 2026-08-30; no hook installed or live request issued.

Raw dispatcher `0x10082f78` receives through proxy +0x44, supplying a
512-byte payload capacity. On a positive receive result, request ID 0
goes to the unsolicited notification path. Every nonzero ID goes through:

1. At `0x10082fec`, snapshot callback-list head from context+0x24c.
2. At `0x10082ff0`, call stock pending completion `0x100822c8`.
3. At `0x10082ff6..0x1008301a`, iterate callbacks, invoke matching IDs,
   and optionally remove the callback after invocation.

This means a registered callback is **too late to prevent pending completion's
typed-value copy**. An isolated request design must either have no stock
pending node/value pointer at all, with globally reserved IDs, or intercept
before completion. Merely checking a lifecycle flag from a later callback
does not protect a reused destination buffer.

The branch at `0x10082fac` enters nonzero-ID handling at `0x10082fe8`.
This is a candidate boundary for investigation, not an approved patch site.
At that boundary r6 is the context and r7 addresses a 16-byte normalized
reply record. Any patch would need an exact displaced-instruction/ABI review,
stack/control-flow restoration, notification preservation, global ownership
checks, and safe late-reply handling before both stock completion and
callbacks. None of those integration gates is passed here.

## Wire frame is not the normalized record

`0x10082666` reads an eight-byte wire header: request ID, followed by a
negative error or nonnegative payload **word count**. It translates a
nonnegative count to bytes and stores a payload pointer/capacity in the
dispatcher record. Thus a one-word scalar reply has:

- wire header second word: 1;
- normalized record second word: 4;
- normalized record +8: payload pointer, not the scalar value.

Errors preserve their negative value. Passing the normalized second word
directly as a lifecycle error would incorrectly treat successful scalar
replies as positive errors. Never treat the normalized structure as a
contiguous wire buffer or follow its pointer without proving its bounds.

## Bounded C wire parser

`firmware/tt-scalar-reply.h` adds an isolated, unlinked parser for exact
8-byte negative-error frames and exact 12-byte scalar-success frames.
It performs bytewise unaligned-safe reads, rejects IDs 0/0xffffffff,
rejects other positive lengths, and preserves the output on rejection.
It neither follows pointers nor retains input storage, routes replies,
reserves IDs, or calls the lifecycle automatically.

The actual-C lifecycle test now also tests all lengths 0..13, malformed
counts, negative errors including INT32_MIN, forbidden IDs, null inputs,
raw scalar bits, and unchanged output on failure. Nine tests pass across
the host-C harness and focused proxy decoders. No sanitizer result is claimed.

Evidence: `reply-interception-path.txt` and
`reply-interception-instructions.txt` in the Phase 6 evidence directory.
Existing `property-read-completion-instructions.txt` establishes the copy
that precedes callbacks. Required next work is a bounded normalized-record
adapter and globally exclusive reply ownership—not installation of this
wire parser at the normalized-record boundary.
