# Request-ID ownership audit

## Candidate-generation hook assembled offline

`tests/request_id_hook_probe.S` replaces only the ten-byte candidate step
at `10082288..10082292` in a synthetic ELF. A four-byte B.W plus three NOPs
redirects to a 40-byte fragment (including literal/alignment) at `10089e34`.
The fragment loads context+0x3fc into r4, filters context r5 against the pinned
DSP context `10003f60`, and for that context normalizes candidates into
1..7fffffff with next-counter wrap to 1. Other contexts retain the original
unsigned increment. It stores the next counter and resumes at `10082292`.

It makes no function call, allocates no stack, and preserves r0/r1/r2/r5/LR.
R4 remains the candidate and r3 is scratch as in the original step. The next
stock instruction overwrites r3 with the callback-list head; subsequent
comparisons establish their own flags. The enclosing stock context lock,
callback/pending collision loops and unlock are not replaced. Both collision
branches return to `10082288`, so retries pass through the proposed hook.

The linked fragment is not applied to an image and not combined with the
production allocator. `test_request_id_hook.py` checks the pinned displaced
bytes, entry target, resume disassembly, signed normalization instructions
and unresolved-relocation absence. Existing actual-C partition boundary tests
also pass. The arithmetic check is not ARM emulation or whole-allocator proof.

This is an implementation lead, not global ownership approval: other ID
producers, a clean activation epoch, high-bit DSP echo behavior and pre-stock
reply interception remain unproved. Existing high-bit stock requests must
not be reclassified mid-flight by installing this fragment. The context
filter and caller register contract still need inclusion in full hook coverage
and byte-level integration tests. No USB traffic or firmware installation.

2026-08-30, offline. No allocator, synchronization primitive, device request
or firmware patch was executed on the TT.

The shared allocator `0x10082278` locks the context, saves the current
counter as its candidate, increments context+0x3fc, scans callback and pending
lists for collisions, excludes 0/0xffffffff, unlocks, then returns the saved
candidate. It does not insert a reservation into either list.

Six direct callers are recorded in the current Ghidra database:
`0x1008205e`, `0x10082bd4`, `0x10083158`, `0x100831b8`,
`0x10083282`, `0x100832da`. These span multiple request families, including
property and state reads. This list is not an exhaustive proof about
indirect calls or computed writes to the counter.

Registration `0x10082376` takes the context lock separately, allocates a
24-byte pending node, copies the supplied ID/value pointer, initializes
notification state and appends it. It does not check whether another node
already has that ID. Allocation and registration are separate operations.
The shared monotonic counter normally distinguishes successive allocations;
the gap alone is not proof of a stock bug. It does mean a new independent
allocator cannot safely register arbitrary IDs merely after an unlocked scan.

Consequences for the prototype:

- Per-owner monotonic IDs are not global reservation.
- No high-bit/private range is currently excluded from stock allocation.
- Picking a large ID only postpones possible collision; it does not prove
  exclusivity or late-reply safety.
- A global reservation policy needs a verified allocator change (including
  all ID-producing paths) or registration under the shared lock with proven
  lifetime. Retaining stock pending nodes consumes a bounded 15-node pool
  and invokes stock completion; it is not automatically a suitable tombstone.
- Existing blocking lock acquisition/list scans cannot be introduced into
  EP0 and called bounded just because this owner uses one request.

Evidence: `request-id-owner-callers.txt`, `request-id-reservation-audit.txt`,
and existing `pending-id-allocator-instructions.txt`. The exploratory third
address `0x10082ef0` in the audit decompilation was a mid-function address
and is not used as registration or ownership evidence.

## Bounded normalized-reply parser

The unlinked `tt-scalar-reply.h` now also validates a copied 16-byte normalized
record against an independently supplied receive-buffer snapshot. Numeric
device addresses are never dereferenced. Scalar success requires status 4,
capacity at least four and wholly inside the supplied snapshot, and a
nonwrapping 32-bit buffer interval of at most 512 bytes. Negative errors
need no payload and do not follow the pointer field. ID 0/0xffffffff and
invalid lengths are rejected; output is unchanged on failure.

Actual-C tests cover wire-count/byte-count confusion, pointer underflow,
one-byte overrun, capacity too small/large, short snapshots, address wrap,
oversized buffers, every incorrect record length 0..32, and negative-error
records without payload. The existing lifecycle/proxy set passes nine tests.

This is a **snapshot validator**, not an installed hook. The adapter must
still prove snapshot/record coherence, buffer identity and ownership,
completed receive status, serialization, and exclusive request-ID routing.
Neither global ownership nor transport admission has passed its gate.

## Registration follow-up and callback-pool constraint

The mapped direct callers of pending registration exactly match the six
mapped allocator callers. Inspection of the batched object-creation path
`0x1008205e` shows each request allocating through `0x10082278` before
`0x10082376`; its batch is at most ten outstanding requests. The command
path `0x10083282` also allocates before registering a null value pointer.
This is evidence for one shared allocation choke point across the mapped
paths, not proof that all indirect or externally supplied IDs are covered.

An instruction-scalar scan for callback-list offset +0x24c and allocator
offset +0x228 found initialization, ID checks, dispatch and removal, but
no insertion in the currently defined instructions. The matches in
`0x1000cce8` belong to a different structure and are not DSP callback-list
writes. Computed offsets, undefined code and other images remain possible;
the negative scan must not be promoted to "callbacks are never registered."

The callback pool's constructor supplies 40 backing bytes and a 20-byte
stride. The audited allocator skips its eight-byte header, so only
`floor((40-8)/20) = 1` node is seeded, at context+0x208. The constructor's
other argument 2 is not the seeded count. There is no demonstrated spare
callback capacity for a growing history of retired request IDs.

Raw callback removal at `0x10082f22` distinguishes head/non-head:

- head match: store zero to context+0x24c;
- non-head match: predecessor.next = removed.next;
- free the removed node through the callback pool.

If a multi-node list were present, head removal would make its suffix
unreachable from the context. With the one-node seeded pool, that condition
may never arise in normal stock operation; no stock failure or live multi-node
list is claimed. It still rules out blindly adding a custom multi-node
reservation scheme using this routine. The pinned regression test preserves
the pool-size/stride/header-skip and both unlink instruction sequences.

Evidence: `request-registration-callers.txt`,
`request-callback-allocation.txt`, `request-callback-allocation-instructions.txt`,
`callback-unregister-owner.txt`, `callback-registration-window.txt`,
`callback-list-offset-users.txt`, plus the existing pool-setup/allocator
instruction dumps. The original exploratory filename
`request-callback-allocation.txt` contains object creation, not callback
registration; only its verified allocator/registration call sequence is used.

Design direction: shared allocator exclusion and a pre-completion owned-reply
route are more promising than consuming stock callback nodes. A partition
must still be proven compatible with DSP request-ID handling and every
ID-producing path, and established from a clean epoch before it can be used.
No allocator patch or private range is active on the device.

## Offline partition policy prototype

`firmware/tt-request-id-partition.h` tests a proposed split: stock candidates
1..0x7fffffff and diagnostic IDs 0x80000000..0xfffffffe. The stock helper
normalizes and advances its counter explicitly in constant time. Simply
adding a high-bit rejection to the existing allocator would otherwise
iterate over 2^31 excluded values when the counter enters that range.
The helper produces one candidate only: the stock lock and list collision
checks must still surround it. It is not an independent allocator.

The diagnostic helper burns IDs monotonically, never wraps, and refuses
exhausted/invalid state without modifying output. A zero high-water is
allowed only after a separately proven clean epoch. Timeouts, partial sends
and disconnects must not reset it. The C test checks stock boundary/wrap
behavior, 65,536 diagnostic allocations and exhaustion/invalid-state cases.
It runs with undefined-behavior trap instrumentation (the host lacks the
shared UBSan runtime); it is not ARM execution or a concurrency proof.

This header is deliberately unlinked. Before installing such a partition,
prove DSP preservation of all ID bits, all stock ID-producing paths, clean
epoch initialization, and pre-completion routing of owned/retired replies.
Existing queued stock high-bit IDs must not be reclassified mid-session.
No stock instruction or live counter was changed. The policy prototype
resolves the arithmetic/wrap design only, not global reservation ownership.

## LPC-side ID width checked in raw instructions

New `request-id-wire-store.txt` shows `100824aa` storing the caller's full
R1 into the request header's second word. The operation/count expression
is built in a different register; it does not mask the ID. Receive code
`10082690/94` loads and stores the full first reply word. Its signed test
uses the second word (status/count), not the ID. Dispatcher `10082faa/ac`
tests ID zero/nonzero, allowing high-bit IDs onto the reply path.

Pending matching at `100822da..e0` and callback matching at
`10082ff6..10083000` use full-word equality. Evidence is the new
`request-id-dispatch.txt` plus the existing receive/completion raw exports.
`tests/test_request_id_wire_width.py` pins those sequences to stock image 0.
The actual-C policy test also exercises high-bit IDs through both our wire
and normalized reply parsers, with success and negative-error records.
Three targeted tests pass.

This establishes the inspected LPC boundaries preserve all 32 ID bits.
It does NOT establish the SHARC peer's request parsing/echo path, every
transport transformation, or every stock ID producer. Synthetic reply
acceptance cannot replace those facts. The proposed partition remains
unlinked and no high-bit request was transmitted.

## Peer trace: distinguish transport byte fields from request IDs

The existing SHARC marker receive window still precedes an identified proxy
request/reply handler. Resolving its previously unnamed immediate extract
operations narrows the field trace: `8d040` extracts eight bits from R9 at
bit 16 into R6; `8d042` sign-extends the low eight bits of R2 into R11;
`8d060` sign-extends the low eight bits of R2 back into R2. These are byte
fields, not evidence that a 32-bit request ID is truncated. Their upstream
values and semantic roles must be established before labeling them IDs.

The decoder now recognizes unsigned and sign-extending Type6 FEXT from
ADI's programming reference, table 12-11 (upper six opcode bits for the
immediate form), with the existing split DATAEX bit/length extraction.
Source: https://www.analog.com/media/en/dsp-documentation/processor-manuals/adsp-2136x_2137x_214xx_pgr_rev2.4.pdf,
printed pages 11-76/78 and 12-10/11, rechecked 2026-08-30.
Tests cover these three pinned words and all 4096 encoded bit/length pairs;
off-scale fields are retained, not simulated. An initial test expectation
of 16-bit fields was corrected to eight after evaluating the raw DATAEX
field. The regenerated artifact and 22 passing SHARC tests are static only.
DSP preservation of request IDs remains open; no live traffic was sent.

## Offline pre-completion reply adapter component

`firmware/tt-owned-reply.h` now composes the bounded normalized-record parser
and lifecycle state machine. For the proposed partition, low IDs (including
notification ID zero) and sentinel 0xffffffff pass to stock without state
changes. Every diagnostic-range ID is consumed by this route: malformed,
nonmatching, late, duplicate, disconnected and terminal-failure replies
never receive the STOCK outcome. A valid matching in-flight scalar/error
reply completes the lifecycle. Deadline equality expires rather than accepts.

The routine receives coherent owned copies, never dereferences the numeric
device buffer address, and does not allocate, wait, call stock completion,
or acquire locks. Actual-C tests cover stock pass-through, malformed lengths,
normalized count mismatch, unrelated IDs, duplicate completion, exact timeout,
disconnect, error without payload access, and every lifecycle phase.
Three targeted C-based suites pass with this component still unlinked.

This is not a hook ready to install. Its caller must establish the global
partition and clean epoch, serialize lifecycle access, and supply a complete
coherent receive record/snapshot. The intended hook must intercept before
`10082ff0` calls stock completion and skip the later callback traversal for
all owned outcomes. An invalid record is not permission to forward it.
Live use before the ID-partition gate would incorrectly consume legitimate
stock high-bit replies. DSP ID handling and transport admission remain open.
