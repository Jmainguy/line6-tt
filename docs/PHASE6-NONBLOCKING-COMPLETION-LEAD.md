# Nonblocking synchronization observation lead

2026-08-30, static only. No firmware changes or live synchronization calls.

The neighboring stock synchronization primitive **0x10016624** reads the
first word of a synchronization object and returns without waiting,
consuming a token or traversing a task list. Raw instructions are preserved
in `sync-neighbor-instructions.txt` at 0x10016624..0x10016634:
save argument, call critical-section entry 0x1001640e, load one word, call
critical-section exit 0x1001641e, return the saved word. The decompiler drops
the saved interrupt-state argument passed in r0; do not use its inferred
signatures as an ABI specification.

The only currently mapped direct caller, **0x1001326c**, uses the primitive
inside an outer critical section during USB endpoint setup, conditionally
signals the object, then initializes it and registers a callback. This
supports count-observation semantics; it does not establish pending-reply
ownership or safe concurrent cancellation.

`0x100823cc` waits on pending record +0x0c through the unbounded
`0x1001657a`. A count peek is therefore a possible building block for a
nonblocking completion check, but not a drop-in timeout fix. Before use:

- Prove the pending record remains allocated across observation/collection.
- Establish completion ordering: result/value writes before notification.
- Prevent another waiter from consuming a token after a positive peek.
- Bound pending-list traversal and protect it against concurrent mutation.
- Define late-reply handling without reusing the request ID prematurely.
- Replace the disproven cleanup path and prove correct unlink/reclaim once.
- Keep payload/value storage alive until completion or safe cancellation.

Do not call the stock blocking collector merely because a previous peek
was positive. Do not expose arbitrary synchronization pointers through USB.
No timed-wait primitive was established by this inspection; the nonblocking
peek narrows the implementation path but does not pass Phase 8.

Evidence under `evidence/derived/firmware/phase6/`:
`pending-wait-primitives.txt`, `sync-neighbor-instructions.txt`,
`sync-count-peek.txt`, and `sync-count-peek-users.txt`. The surrounding
instructions also distinguish initializer 0x10016564, wait 0x1001657a,
signal 0x100165ce, and count peek 0x10016624; nearby addresses are not
interchangeable APIs.

## Completion ordering and a bounded pool

The existing `property-read-completion-instructions.txt` establishes that
the receiver stores the result at pending +0 at 0x100822ec, performs any
typed-value copy, and only then signals pending +0x0c at 0x10082358.
It holds the context mutex from 0x100822d0 until 0x1008235e, and enters an
interrupt critical section before signal/unlock. The completion handler
does not unlink or free the pending record. Registration initializes result
to zero, so **result == 0 is not a completion flag**.

Signal 0x100165ce directly wakes a task already waiting on the object, or
increments the count (capped at its maximum) if no task is waiting. Thus
count zero can describe either an unfinished request or a completed request
whose notification went directly to a waiter. A future poller must own its
request exclusively; it cannot inspect arbitrary stock requests and infer
completion from count alone.

Pool setup supplies size 0x18, another parameter 0x10, backing length
0x180 and address context+0x254. **Correction after following the allocator:**
the 0x10 parameter is not the seeded node count. Initializer 0x10014454
starts nodes at backing+8 and seeds `(backing_length-8)/stride` nodes.
For this pool that is **15 nodes**, at context+0x25c+24*k for k in [0,15).
The earlier proposed backing+24*k/16-node validation rule was incorrect and
was never implemented or used for live reads. Visited-slot tracking must
reject cycles/repeated nodes; runtime pool provenance must still be proven.

The collector's raw instructions retain the predecessor in r6 before the
wait at 0x100823f8, then use it for unlinking at 0x1008240e after reacquiring
the context mutex. This requires a lifetime/serialization invariant across
the wait that has not been established for multiple request owners. Do not
copy that algorithm into a new poller: re-find the node and predecessor
under protection at collection time. This is a conditional concurrency
hazard, not evidence that the existing single-owner stock path has failed.

Together these findings support designing an exclusively owned, bounded
pending transaction, but underlying transport waits, late replies, pool
ownership and reclamation still need resolution before implementation is
safe to install. No firmware or live request state changed in this audit.

## Allocator and request-ID reuse follow-up

`pending-pool-allocator-instructions.txt` proves the eight-byte skip,
division-derived node count and 24-byte stride. List-pop 0x100143dc returns
zero at the sentinel. The allocation failure branch at 0x100144c0..c8
initializes a local list object and **still returns zero**; it is not heap
fallback allocation. The allocated-count statistic is incremented before
list-pop and not decremented in that failure branch, so it is not a reliable
live count of pending records after allocation failures.

The request-ID allocator at 0x10082278 increments context+0x3fc modulo
32 bits, skips 0 and 0xffffffff, and checks IDs against the current callback
and pending lists. `pending-id-allocator-instructions.txt` preserves the
exact search. It has no retained history of IDs after removal. Consequently
timeouts cannot reclaim and immediately reuse an ID based only on list
absence: a late remote reply could still carry it. A new implementation
needs an explicit late-reply policy (retained reservation/tombstone or a
proven transport/session reset), plus bounded collision search and list
validation. No reset or timeout-cancellation API has been established here.

Additional evidence: `pending-pool-allocator.txt`, `pending-pool-layout.txt`.
This corrects the earlier geometry assumption before it could affect any
installed firmware, and narrows the remaining ownership work.

## Offline bounded pending-list decoder

`tools/decode_pending_snapshot.py` now decodes only a supplied 384-byte pool
copy plus its head value. It reuses the existing hash-pinned
`property_cache_layout.analyze()` geometry (which already correctly modeled
the eight-byte skip and 15 seeded slots), avoiding a second address table.
It follows links only within that supplied copy, rejects non-slot pointers,
cycles, duplicate/reserved IDs and unexpected notification count/maximum,
and visits at most 15 nodes. Value pointers are retained as raw numbers and
never followed; unlinked slots are not interpreted as allocated records.

All records retain `completion=unknown`: structural consistency is not
atomicity, ownership or completion proof. Four tests pass, including a
full 15-node chain, empty chain, corrected alignment, cycles, duplicate IDs,
bad counts, truncated copies and non-pinned firmware. No live pool snapshot
command has been added; no arbitrary-memory read policy has been expanded.

## A stock try-lock entry exists

The raw mutex instruction range reveals **0x100164aa** between the blocking
acquire and release routines. `context-try-lock.txt` confirms that it checks
execution context, enters a short interrupt critical section, and returns
without scheduling: if the mutex owner is the current task it increments
recursion depth; if unowned it stores the current task and depth 1; if owned
by another task it returns -1 without changing the mutex. The context check
can also return -1. Thus failure must not automatically be labelled merely
"busy" until the caller's execution context is verified.

`context-mutex-instructions.txt` at 0x100164aa..0x100164ee verifies those
branches. The ordinary acquire 0x1001643c can instead enqueue the current
task and schedule on contention, so it is unsuitable for a bounded USB
handler. A direct-reference search found no mapped callers of the try-lock;
that limits runtime evidence but does not erase its decoded instructions.

This supplies a candidate nonblocking acquisition primitive. It does not
make the whole transaction bounded: release 0x100164f0 can scan the task
list and wake a waiter, underlying stream writes may wait, and the USB
handler's actual task/mode remains to be established. Try-lock also modifies
mutex state; it is not part of the currently installed read-only snapshot
policy and was not called live. Avoid holding a context mutex across a USB
round trip, and never unlock after a failed acquire.

Evidence: `context-mutex-primitives.txt`, `context-mutex-instructions.txt`,
`context-try-lock.txt`, `context-try-lock-users.txt`.

## Execution-context check: CONTROL, not IPSR

`context-mode-check-instructions.txt` resolves the context predicate at
0x10016424: it reads CONTROL, computes `1 - CONTROL`, and clears the result
on unsigned borrow. Thus CONTROL=0 returns 1; CONTROL>=1 returns 0. The
mutex callers reject the nonzero result. Do not substitute the decompiler's
suggestive helper names for this actual register test.

The installed architectural health command observed IPSR=0, including after
the user's subsequent reboot (USB bus 1 address 88). This places the sampled
handler in Thread mode, but does not reveal CONTROL, privilege or stack
selection. It therefore does not establish that try-lock is legal here.
No mutex primitive was called live. Determining CONTROL and bounding the
release/transport paths remain prerequisites for a new transaction path.
