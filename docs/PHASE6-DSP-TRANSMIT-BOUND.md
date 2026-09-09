# DSP transmit bounds and whole-frame submission lead

## Read-only frame construction and internal policy boundary

The pinned proxy method `10082792` builds opcode **8**, with an eight-byte
object/property prefix, using the caller's request ID. The common header
builder converts that length into two payload words: the 16-byte request
is little-endian words `08000002, request_id, object_handle, property_id`.
Opcode 7 is a state/mode operation, not this scalar property read. The
instruction regression now pins the method's opcode and prefix stores.

`firmware/tt-property-read-frame.h` encodes only that opcode/length. It takes
a selector into at most 16 firmware-owned scalar bindings, never a supplied
opcode. It rejects empty/null policy, excessive count, out-of-range selectors,
disabled/non-scalar records, and IDs outside the diagnostic partition, leaving
output unchanged. Each accepted output is exactly 16 bytes. An internal
policy record's enabled flag must not be populated from host bytes.

There are **no approved live bindings yet**. Test handles/properties are
synthetic. Catalog names alone cannot populate this policy: live object
identity, scalar type, read semantics and invalidation lifetime must be
established for each entry. A zero-entry production policy would deny all
requests; the encoder is currently unlinked, not a new public command or
completed allowlist. The eventual USB request should select a verified entry,
not carry arbitrary object/property IDs or full wire frames.

The actual-C encoder test checks rejection without output changes and passes
its emitted bytes into the existing independent Python property-read decoder;
the write decoder rejects them. Six focused encoder/read-submit/property
tests pass. No DSP request or other device traffic was sent.

## Prepared-request submission connected to lifecycle offline

`firmware/tt-read-submit.h` now joins the existing ring helper and read
lifecycle. Under one caller-provided serialized interval it checks connection
liveness, polls the original deadline, requires PREPARED, verifies the frame's
full 32-bit ID matches the prepared diagnostic ID, attempts complete admission,
then marks INFLIGHT before returning. A reply must not be allowed to run between
publication and that lifecycle transition. This header specifies but does not
implement the outer critical section.

Busy publishes nothing and retains PREPARED with the same ID and deadline;
it must not be passed to `tt_read_admitted(...,0)`, which correctly treats a
reported partial admission as fatal. Malformed ring state produces SEND_FAILED
and retains the burned ID. Wrong IDs and expired/nonprepared requests never
reach ring submission. Disconnect invalidates locally without following any
supplied ring/frame pointers. Once PUBLISHED, a repeated operation is rejected;
slow completion is not permission to retransmit.

The caller must kick transmission after leaving serialization on PUBLISHED.
The frame's opcode/object/property are still required to pass a separate
allowlist before this function; matching a diagnostic ID is not command
authorization. Global stock-ID exclusion and connection truth remain external
requirements. No host-selected pointer or arbitrary frame API is exposed.

`tests/read_submit_test.c` exercises actual C busy/retry, ID mismatch,
publication followed by immediate reply, duplicate submission rejection,
deadline boundary, disconnect and malformed-ring terminal failure. Its frame
is deliberately synthetic and never sent. The four targeted submission,
ring, lifecycle and reply suites pass. This is host logic evidence, not proof
of interrupt exclusion, target latency, live DSP completion or USB integration.
No installed firmware or device state changed.

## Fixed 16-byte publication helper implemented offline

`firmware/tt-frame-ring.h` now implements the reader-sized all-or-nothing
operation over supplied ring metadata/storage and an already validated,
disjoint 16-byte frame. It obtains the prototype custom admission flag,
checks the fixed DSP storage/capacity, cursor/count correspondence, zero
unpublished producer bytes, and queued/in-flight/occupied consistency.
The arithmetic avoids overflowing a sum of untrusted modular distances.
Malformed metadata poisons custom admission without writing the ring.

If fewer than 16 bytes are free, it returns busy with ring metadata and
storage unchanged. In-flight bytes remain occupied until release, not just
dispatch. On acceptance it performs exactly sixteen byte stores with masked
wraparound, updates the write cursor and producer accounting, invokes the
supplied publication barrier, then publishes the new byte count. It returns
16 and releases custom ownership. It does not kick the worker, wait, follow
metadata pointers, allocate an ID or validate the DSP command's semantics.

`tests/frame_ring_test.c` tests the actual C under UBSan: every one of 512
cursors and 513 occupancies in two counter epochs (525,312 cases), including
UINT32 wrap and queued/in-flight division. It verifies unchanged data on
busy, exact overwritten bytes on success, unchanged consumer/release fields,
and old published count at the barrier callback. Eight single-field malformed
metadata cases are rejected without ring changes. A stock-active guard
returns before touching even null supplied ring/frame pointers.

This is neither a concurrent ring algorithm nor installed firmware. The
caller must supply one valid serialized interval excluding stock producers,
consumer updates and reset; valid, nonoverlapping buffers; an infallible
bounded target barrier; a live connection; and reserved request/result state.
The host barrier observes source-level order, not ARM hardware ordering.
The helper's volatile ring accesses do not themselves establish synchronization.
No source-level success claim implies DSP completion. Target compilation,
combined fit, real barrier/kick integration, command allowlisting, epoch and
hook coverage, and live gates remain. No device operation was performed.

## Kick scheduling bound refined (2026-08-30)

The scheduling path is now distinguished from the worker's draining path.
`1000a1ba` conditionally marks stream+0x1c2 and submits stream+0x190 to
`10084524`. That function rejects a null owner, enters a critical section,
and appends only when the item's first link is zero. The list append at
`100143ca` consists of four link stores; it neither allocates nor waits for
queue capacity. Already-linked submissions coalesce rather than reserving
another execution.

Notification `100165ce` is not constant-time: it scans the list obtained
from `10016828` (head at `10000060`), comparing each task's wait object
at +8 and following +0x28 until a match or null. The separately audited
registration/list rebuild covers 16 regular records; the idle record is
not part of this list. Consequently, **with intact stock list invariants**,
this scan performs at most 16 comparisons. There is no local cycle limit
in the signal routine, so this is not a corruption-resistant bound.

On a match the routine clears the wait object, sets task flag bit 1,
restores its critical-section state, and calls `10009274`. Raw instructions
there write `10000000` to ICSR at `e000ed04`, execute ISB, and return.
It requests a task switch; it does not itself wait for DSP completion.
Without a match the notification count increments and is capped at its
configured maximum. This resolves the scan's structural bound, **not**
a wall-clock USB deadline: preemption, nested critical-section semantics,
and runnable worker execution still affect when the caller resumes.

The next integration decision remains whole-frame producer ownership.
Neither this bounded list scan nor coalesced queue insertion closes the
stock writer's unlocked-copy window. Do not call a blocking stock writer
from the shared transport worker, and do not infer that IRQ-disabled
queue insertion makes the complete request path safe.

Evidence: `tx-kick-queue-path.txt`, `tx-kick-queue-instructions.txt`,
`tx-kick-list-and-signal.txt`, `tx-kick-signal-instructions.txt`,
`tx-kick-scheduler.txt`, `tx-kick-scheduler-raw.txt`, and
`tx-kick-taskhead-raw.txt`, under the Phase 6 evidence directory.
`test_tx_producer_exclusion.py` pins the queue branch, scan, head accessor,
and scheduler-request instructions against the decoded image hash.
Together with `test_decode_task_snapshot.py`, 11 tests pass. These are
static regression and supplied-snapshot tests, not device execution.
No device access, firmware packaging, or installation occurred.

Offline stock-image disassembly only. No DSP request, ring write, timeout
change, task creation or firmware installation was performed.

## The stock writer blocks and can partially enqueue

The stream vtable at 0x1000ae00 has write slot +4 = Thumb 0x1000a32f.
Proxy wrapper 0x10082488 invokes precisely that slot. Raw instructions for
0x1000a32e prove this behavior:

1. Acquire stream+4 through 0x100151a2, which calls the blocking recursive
   mutex acquire 0x1001643c.
2. Require stream state +0x1bc == 3; otherwise return -4.
3. Query free space in the transmit ring at stream+0x50.
4. With no space, kick transmission via 0x1000a1e8 and call 0x1000a1a8
   with selector 2. That waits via 0x1001663a, without a per-call deadline.
5. With space, release the mutex, copy min(remaining, free) into the ring
   through 0x1001468e, then reacquire and repeat.
6. Once all bytes are copied, possibly set flag +0x1c7 bit 3 and return
   the original requested length. A later state error instead returns -4,
   without reporting how many bytes were already placed in the ring.

Therefore a successful space check before calling this API does not itself
prove boundedness: mutex acquisition can wait, and competing producers or
state changes have not been excluded. A failed write is not proof that zero
bytes escaped. Retrying a complete message after such an error could append
a duplicate header after a partial message.

## Timeout fields are not a nonblocking flag

0x1000ac60 stores +0x1d0 and calls 0x1000a15a, which configures +0x1d4
and +0x1c8. The receive/service callback 0x1000a56e reloads +0x1d8 upon
incoming traffic and decrements it in event 4. Expiration calls
0x1000a4c8 with -28. These are connection/service-liveness controls, not
an observed writer-specific deadline. No units are assigned here.

The connection constructor defaults these settings to -1. Setting them
globally to force a USB request to return risks failing the shared stream;
it is not cancellation of one pending DSP request. No such setting changed.

## Exact ring geometry

Context initialization at 0x100821e6 passes context+0x10 to 0x100829ec.
That constructor passes context+0x1c to 0x1000ac70 with storage 0x1000898c,
receive capacity 0x80 and transmit capacity 0x200. Raw 0x1000ac70 and
0x10014548 verify the argument interpretation, which the decompiler omits.

For the previously pinned context 0x10003f60:

| Item | Address | Size |
| --- | --- | --- |
| Stream object | 0x10003f7c | not newly inferred here |
| Receive ring metadata | 0x10003fac | 32 bytes |
| Transmit ring metadata | 0x10003fcc | 32 bytes |
| Receive storage | 0x1000898c | 128 bytes |
| Transmit storage | 0x10008a0c | 512 bytes |

The 32-byte byte-ring structure is **different from audio command 0x27's
40-byte ring metadata**. Do not reuse that live decoder for these addresses.
0x10014524 computes occupancy as word(+0x1c)-word(+0x10);
0x1001452c computes free space as capacity(+4)+word(+0x14)-word(+0x18).
All six cursor/counter words at +8 through +0x1c initialize to zero. Their
paired publication/consumption semantics need further tracing; do not equate
all four counters or assert `free + occupancy == capacity` mid-operation.

## Header sender cannot accept arbitrary short-write semantics

Raw 0x1008249a writes an eight-byte header through 0x10082488, checks only
whether its signed return is negative, then writes the optional object
header. It does not compare the first return against eight. This is
compatible with an assumed all-requested-bytes-or-error stock writer, but
unsafe if that slot is replaced with a generic short-returning nonblocking
writer. Do not change the shared vtable's semantics.

## Viable direction, still gated

The identified Bypass model payload is 396 bytes. Its complete inner
request is 8 bytes of proxy header + 4 bytes of object handle + 396 bytes
of payload = **408 bytes**, below the 512-byte transmit capacity. Thus this
specific message does not inherently require multi-round-trip streaming.
Available space at runtime is not established by capacity arithmetic.

A custom submission path can be designed to either enqueue the complete
already-validated frame once, or return busy without publishing any bytes.
Before implementation, prove exclusive producer ownership, consumer/index
publication ordering, bounded lock/unlock behavior and the transmission
kick. Reserve the request ID and completion storage before publication;
after publication retain ownership through late replies rather than treating
a host timeout as permission to free it. Frame acceptance into the ring is
not remote execution success. Larger model payloads still require a separate
serialized streaming design; this finding does not generalize to every model.

Evidence under `evidence/derived/firmware/phase6/`:
`client-stream-vtable.txt`, `stream-write-policy.txt`,
`stream-write-policy-instructions.txt`, `stream-write-ring-and-kick.txt`,
`proxy-header-write-instructions.txt`, `stream-timeout-setting-callers.txt`,
`stream-timeout-setter-instructions.txt`, `proxy-stream-construction.txt`,
`proxy-stream-ring-geometry.txt`, `proxy-stream-constructor-instructions.txt`,
`client-ring-construction-instructions.txt`, `byte-ring-primitives-instructions.txt`.

## Publication and delayed reclamation

Following both ends resolves the four counters for this TX ring:

| Offset | Role on this path | Evidence |
| --- | --- | --- |
| +8 | Dispatch cursor | Consumer 0x1000a82c advances it with scatter lengths |
| +0xc | Producer copy cursor | 0x100145b8 advances it after each memcpy |
| +0x10 | Dispatched byte count | Consumer increments before lower transport submission |
| +0x14 | Released byte count | Completion callback 0x1000a4e8 increments on nonnegative completion |
| +0x18 | Producer accounting count | 0x1001468e increments after copying all available chunks |
| +0x1c | Published byte count | 0x1001468e adds the copied count through 0x1001451c last |

0x100145b8 copies before advancing the write cursor; it does not publish
each wrapped chunk. 0x1001468e finishes its loop, then updates +0x18 and
finally +0x1c. For a valid ring and a request no larger than free capacity,
the copy needs at most two nonempty chunks. This is a software ordering
observation, not yet a complete interrupt/memory-ordering proof.

Consumer 0x1000a82c obtains up to two scatter spans through 0x100146f2,
retains their pointers in a transport descriptor, and advances +8/+0x10.
It does not release that storage at dispatch. The descriptor carries its
byte count at +0x44. Its callback is pinned by literal 0x1000ad58 to Thumb
0x1000a4e9. On nonnegative completion that callback adds descriptor+0x44
to stream+0x64, which is TX ring+0x14. Negative completion fails the stream
instead. This callback is lower-transport completion, not DSP request success.

Consequently, queued = published-dispatched, in-flight = dispatched-released,
and occupied = producer-accounting-released (all modulo 2^32). An empty
queue may still have 408 bytes in flight and only 104 bytes free. Reusing
those bytes before callback reclamation could corrupt referenced payload.

`tools/decode_dsp_tx_ring.py` decodes only an exact supplied 32-byte TX copy.
It preserves raw words, checks fixed geometry, modular distances and cursor
consistency, and reports plausible free space only if the snapshot fits all
checks. It never dereferences a pointer or authorizes submission. A copy
taken between cursor/count updates can legitimately fail those checks.
Five tests pass: empty/full, delayed release, unsigned wraparound, malformed
geometry/inconsistent counters and exact-length enforcement. This is an
offline decoder, not a new installed RAM-read command.

Evidence: `tx-ring-publication.txt`, `tx-ring-publication-instructions.txt`,
`tx-ring-final-publish-instructions.txt`, `tx-ring-scatter-view.txt`,
`tx-consumer-valid-entry.txt`, `tx-consumer-start-instructions.txt`,
`tx-consumer-dispatch-instructions.txt`, `tx-completion-callback-literal.txt`,
`tx-buffer-completion.txt`, `tx-buffer-completion-instructions.txt`.
The exploratory 0x1000a8ac decompile in `tx-ring-consumer.txt` starts inside
the routine and is not authoritative; the verified entry is 0x1000a82c.
That file's separate 0x10084524 function shows the kick queues work and
signals a task; its complete boundedness remains to be established.

Remaining before any whole-frame writer: exclusive producer ownership,
failure behavior during copying/publication, bounded synchronization and
kick, request-lifetime storage and the normal Phase 8 rollback gate.

## Batch boundaries do not establish exclusive producer ownership

The model-send wrapper 0x10082020 calls 0x100821c6(context,1), sends through
proxy slot +0x10, then calls 0x100821c6(context,0). Tracing its indirect
calls rules out interpreting this pair as a message mutex:

- Proxy vtable 0x140100dc slot +0x60 contains Thumb 0x100827b5.
- 0x100827b4 invokes proxy+8's callback. Constructor 0x100829ec installs
  Thumb 0x100829df there.
- 0x100829de calls 0x1000ac28(stream, !batch). That function briefly takes
  the stream mutex and clears/sets stream+0x1c6 bit 1. Enabling it also
  calls the transmit kick, then releases the mutex.
- 0x100821c6 stores the supplied batch state at context+0x8a8. When ending
  the batch, it additionally invokes stream vtable +0xc with argument zero,
  the non-draining branch of 0x1000a2d2. That branch still takes a mutex
  and schedules work; it is not a proven bounded USB helper.

Thus batch begin suppresses normal end-of-write auto-kick; it does not
reserve the producer cursor or keep a lock across subsequent writes. Even
with auto-kick disabled, the full-ring branch of the writer explicitly
kicks and waits, so batching is not atomic publication of a whole message.

0x10081eec and 0x10081e84, called before the send, walk/free child and
property structures with short context-lock sections. They do not hold the
context mutex around the model payload write. Pending registration and ID
allocation likewise have their own scoped locks. Higher-level application
serialization may exist, but has not been established for every producer;
these findings are not a claim that stock firmware interleaves messages.

**Design consequence:** a new USB producer cannot use only a context
try-lock, the batch flag, or a plausible free-space snapshot as its exclusion
proof. A stock producer may already be in the unlocked copy window. A
future design must either submit through an established single-producer
owner, or make all relevant producers participate in the same proven
reservation/locking protocol. Patching just the new producer is insufficient.
Changing the stock writer to retain its lock during copying is a possible
design to investigate, not an approved patch: callback execution context,
lock ordering and the full-ring wait path must be audited first.

Evidence: `proxy-message-locking.txt`, `proxy-owner-entry.txt`,
`proxy-owner-instructions.txt`, `proxy-batch-boundary.txt`,
`proxy-batch-boundary-instructions.txt`, `proxy-flush-vtable-slot.txt`,
`proxy-batch-callback.txt`, `proxy-batch-callback-instructions.txt`,
`stream-auto-kick-setting.txt`, `stream-auto-kick-setting-instructions.txt`,
`proxy-send-wrapper-callers.txt`, `model-selection-lock-callers.txt`.
No live state changed in this investigation.

## Counterexample: coherent idle snapshots cannot establish admission

The reservation audit now has an instruction-pinned regression in
`tests/test_tx_producer_exclusion.py`. It excludes a tempting shortcut:
waiting for several identical, empty, structurally plausible snapshots and
then inserting one complete custom frame under a short critical section.

The stock helper caches the destination cursor in r10 at `0x100145c0`,
uses it for memcpy at `0x100145e6..0x100145ea`, but reloads the shared
cursor at `0x100145f6` before advancing it. Its caller has already released
the stream mutex at `0x1000a376`; reacquisition is only at `0x1000a390`.
The accounting/publish updates occur later at `0x100146be..0x100146ca`.
The regression checks these bytes against the pinned decoded stock image,
not just the saved decompiler output.

An illustrative interleaving starts with an empty ring and a stock eight-byte
write paused after caching cursor zero. A custom producer sees unchanged,
fully coherent empty metadata, inserts sixteen bytes, and publishes them.
Stock then resumes and overwrites the first eight bytes using its cached
destination. It advances the newly loaded cursor from sixteen to twenty-four
and accounts/publishes another eight bytes. All cursor/counter consistency
checks now pass, but the queued twenty-four bytes contain eight stock bytes,
eight surviving custom bytes, and eight stale bytes—not either serialized
ordering of the two intended writes.

This is an offline counterexample under an interleaving not yet excluded by
an ownership proof, **not an observed stock race or a scheduler simulation**.
It demonstrates that stronger snapshot coherence, repeated idle samples,
zero accounted-but-unpublished bytes, and atomicity of only the new insertion
cannot supply the missing exclusion. Even post-insertion metadata checks
cannot reliably detect the corruption. The decoder's internal variable is
now named `accounted`, not `reserved`; existing report fields remain stable.

Next integration work must identify an owner encompassing an entire proxy
frame (including separate header/object/value calls), or introduce a shared
protocol in which all relevant producers participate. Merely keeping the
stream lock over each individual copy would not by itself establish those
frame boundaries. No custom producer was implemented or installed here.

Verification: the producer-exclusion, TX decoder, read-lifecycle and pending
cleanup suites pass together: **15 tests**. This advances the transport
design audit only; Phase 6 and subsequent live/write/audio gates remain open.

## Actual streamed-frame execution and failure boundary

`tests/test_stock_streamed_frame_execution.py` now executes pinned stock
100824fa..1008257a instructions, with only readiness/header/source-read/
stream-write leaf calls modeled. The selected272-byte synthetic payload is
read and written as128/128/16 bytes following a single header. The fifth,
sixth and seventh arguments retain their original stack ABI; source scratch
and stock guest stores stay within the168-byte frame. Success returns16
(the final chunk count), not the total272. All exits restore the caller SP.

Header failure-7 performs no source read/write. Source failure-8 or short
read returns-24 without a payload write; write failure-9 and short-write-25
return immediately without another source read. These cases share the real
stock epilogue. Six actual-control-flow tests passed in0.09s.

This turns the saved decompiler's chunk/failure structure into executable
evidence. A producer-admission wrapper must remain active across the header,
every source read and every write, and release on every tested error path.
Its success test must not confuse the returned final chunk size with the
total frame length. The test does not execute physical I/O, prove task
ownership, model source-read sleeps, or install the existing wrapper prototype.

During this offline work USB remained1/98 with combined-candidate committed
state3/error0 CRCfc681ef0; the normal restart remained pending. No new
diagnostic command, reset or firmware write was sent in this turn.

## Whole-frame wrapper composed with the real streamed sender

The streamed-frame execution suite now links the existing entry patch,
displaced-instruction trampoline, ABI wrapper and actual compiled admission
helpers, then executes them around the pinned stock sender. Unlike the older
branch-only link test, stock chunk-loop and error epilogue instructions run.
Only readiness/header/source-read/stream-write leaf I/O remains modeled.

For each leaf call the DSP-specific admission state is exactly stock_active1,
custom_active0, poisoned0. This includes the single header and every source
read/write in the128/128/16 sequence. Thus the wrapper does not release
between chunks. All six success/error cases return with stock_active0;
negative results leave poisoned1, while successful return16 leaves poison0.
Both original PRIMASK0 and1 are restored before each leaf call and on return.
Admission-state guest stores occur masked, and other guest writes stay within
the bounded208-byte combined wrapper/stock stack. Original caller SP returns
unchanged. This is guest execution evidence, not an installed stack margin.

The24 wrapped/unwrapped execution cases plus two existing linkage variants
passed together: **26 tests in0.71s**. Existing deterministic linkage and
displaced-byte checks remain intact. The experiment uses its documented
synthetic state at200022e4 and code at10089930; those sections are not added
to the currently installed firmware by these tests.

Still open before production integration: equivalent composed fixed/notification
paths, caller coverage, startup ownership epoch, installed worst-case stack,
NMI/HardFault producer exclusion, and custom admission/publication integration.
This result does not authorize live DSP writes or asynchronous property reads.

## Fixed and notification senders composed as well

The same suite now executes stock fixed sender100824cc..100824fa and
notification sender1008257a..100825c6 under their real entry patches,
trampolines and compiled admission helpers. It checks original stack arguments,
the notification's all-ones request ID, fixed extra length0, notification
extra length16, and the notification's actual tail branch to its payload
writer. Admission stays active through that tail call and exits exactly once
when it returns. Both entry PRIMASK values are preserved outside the helpers.

Ready=false returns-4 with no header/write; header failure-7 skips the separate
notification payload; notification write failure-9 propagates. Negative exits
release stock_active and poison custom admission, while successful exits
release without poisoning. All guest stores stay within the12-byte admission
state or bounded80-byte wrapper/stock stack. Fixed payload transmission is
inside the modeled header helper, not a separately modeled write operation.

Combined suites: **40 passed,2 skipped in0.79s**. The two explicitly skipped
combinations are fixed-sender separate-write failures, which do not exist at
this modeled leaf boundary; they are not passed I/O tests. Header construction,
physical transport, scheduler interleavings, installed stack sufficiency and
complete producer coverage are still outside these tests. No wrapper or DSP
write command was installed. USB remained1/98, committed state3/error0 while
the combined read-only diagnostic's restart was pending.

## Entry-reference inventory across primary and secondary

`tools/audit_dsp_frame_entries.py` scans the pinned primary elements and
secondary image for BL/unconditional B.W candidates to the three frame
entries, common header and write leaf. It also searches every byte offset
for exact little-endian entry addresses, both even and Thumb-tagged.
The preserved report is `dsp-frame-entry-inventory-20260831.json`.

There are31 direct candidates:16 fixed,3 streamed,5 notification,3 header
and4 write-leaf sites. Header sites are100824ee/10082524/100825a4, inside the
three wrapped bodies. Write-leaf sites100824b6/100824c6 lie inside the header,
with1008254e in the streamed body and100825b8 the notification tail branch.
These agree with the existing instruction listings and composed execution.
No exact even/Thumb-tagged entry literals were found in this scope.

Two pinned inventory/rejection tests passed in0.09s. This narrows direct
entry coverage but explicitly does not prove all producers: computed pointers,
interior entry points, conditional transfers and alternate stream writers
remain outside this inventory. No live DSP traffic or firmware change occurred.
