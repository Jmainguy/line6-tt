# Proxy frame ownership: candidate interception boundaries

## Real-helper linkage replaces stand-ins in a second test variant

The trampoline regression now builds both inert-helper and real-helper ELFs.
Defining `TT_REAL_ADMISSION_HELPERS` excludes the assembly stand-ins and links
`frame_hook_helpers_probe.c`. The full isolated real-helper code is **264
bytes** at `10089930..10089a38`; the three entry patches remain four bytes
each. This is an isolated fit test: it is not simultaneously placed with
the 416-byte lifecycle/reply reader at that same base.

The 12-byte admission state is explicitly zero-initialized PROGBITS at
`200022e4..200022f0`, following the prior bridge/lifecycle layout's end.
The extracted state contains twelve zeros and is writable data, not code;
no stock BSS initialization is assumed. Actual loader delivery and bank
ownership are still unproved. Production linker scripts are unchanged.

Tests decode all nine wrapper BL targets from linked bytes, verifying they
reach the chosen enter helper, displaced-prologue trampoline and exit helper,
as well as the six entry/resume branches. Both variants have no unresolved
relocations. The real helpers retain their PRIMASK/DMB sequences after linking.
Compiler stack reports are zero bytes for entry and eight for exit, in
addition to the 40-byte wrapper. This does not include the original function,
its callees, interrupt stacking or scheduling context.

The initial section-type assertion failed because readelf pads columns with
multiple spaces; it now parses whitespace rather than changing the ELF. The
combined targeted suites pass eleven tests. No image packaging, device read,
or installation occurred. Next integration work must place this code alongside
the real reader/bridge rather than adding independent size estimates, and
must validate caller stack headroom and intercepted return semantics.

## Instance-specific helpers implemented offline

`firmware/tt-frame-instance.h` filters numeric proxy identity to `10003f70`
(pinned DSP context `10003f60` + constructor offset `0x10`). It never
dereferences an arbitrary proxy or uses a changing proxy+4 binding to decide
whether an exit should decrement. Entry returns ticket 1 only after a
successful counter increment; ticket 0 is untracked. Exit consumes that
ticket and preserves negative results as sticky poison. Invalid ticket
values poison without decrementing. These tickets are per-invocation booleans,
not unique IDs or protection against duplicated/missing hooks.

`tests/frame_hook_helpers_probe.c` supplies concrete ARM entry/exit helpers.
Each saves PRIMASK, disables configurable interrupts around its short state
transition, then uses DMB and restores the saved PRIMASK. Restoring the saved
mask rather than CPSIE preserves an already-masked caller. The compiler emits
no external calls in either helper. The whole stock send is NOT inside this
critical section: its open count survives normal scheduling until exit.

Requirements remain: privileged caller context, no NMI/HardFault producer,
intact saved interrupt state, instance/lifetime coverage, correct initialization,
and stack budget. This does not implement custom copy/publication or prove its
memory ordering. Nor does it substitute for teardown invalidation. A tracked
negative return conservatively disables custom admission even for an unbound
proxy that sent nothing; ordinary stock result propagation is unchanged.

The host instance test covers unrelated/null identities, overlapping entries,
entry-ticket exit pairing, negative results, overflow and invalid tickets.
The ARM compilation test checks PRIMASK save/restore, DMB, absence of CPSIE
and out-of-line calls. It checks generated instruction structure, not hardware
execution or a worst-case deadline. Two new tests pass. Helpers are still an
offline object: the synthetic trampoline ELF continues using its explicitly
inert stand-ins until the combined linkage test is extended. No production
build, firmware image, or device was changed.

## Entry redirection and displaced-prologue link test

The companion `tests/frame_hook_trampoline_probe.S` and `.ld` now supply
separate four-byte entry-branch sections at stock addresses and three
eight-byte original-function trampolines. No section is applied to an image.
Each trampoline replays exactly four original bytes then uses non-linking
B.W to resume at entry+4:

| Entry | Replayed instructions | Resume |
| --- | --- | --- |
| 100824cc | push {r0,r1,r2,r4,r5,r6,r7,lr}; mov r4,r0 | 100824d0 |
| 100824fa | push {r4,r5,r6,r7,r8,r9,lr} | 100824fe |
| 1008257a | push {r0,r1,r2,r4,r5,r6,r7,r8,r9,lr} | 1008257e |

These displaced instructions have no PC-relative operand. Their register,
stack and LR effects are retained at the trampoline; the resume branch
preserves the wrapper return LR and skips the replaced entry. The assembled
four bytes in every trampoline compare exactly with the SHA-pinned stock
image, including instruction width. The test decodes entry and resume branch
destinations from linked bytes, not symbol names alone, and verifies no
unresolved relocations in the synthetic ELF.

The isolated second-bank probe totals 158 bytes: 126 wrapper bytes, two
input-section alignment bytes, 24 trampoline bytes, and six bytes of inert
entry/exit helper stand-ins. The initial size assertion omitted alignment
and failed at 156; it was corrected to explicitly check the two-byte gap.
This total does NOT measure integrated admission helpers or the real bridge.
The inert helpers implement no exclusion and make this artifact unsuitable
for installation even if its branches are correct.

`tests/test_frame_hook_trampolines.py`, ABI, admission, producer exclusion,
reply, ID and lifecycle suites pass eight tests. This advances the entry
patch strategy from a sketch to linked byte evidence, not CPU/live proof.
Before a candidate, prove no reachable control-flow enters the overwritten
instruction interiors, implement instance-specific serialized helpers,
validate return classification and aggregate stack, and establish memory
ownership/loader delivery. All installation and later-phase gates remain.

## Whole-call wrapper ABI prototype

Raw stack accesses establish five arguments for the fixed builder, seven
for streamed, and six for notification. In particular, streamed pushes 28
bytes and reserves 140, then reads original-SP +0/+4/+8 at local offsets
168/172/176. A four-register-only wrapper would silently corrupt its source
pointer and length. The instruction-pinned producer test now covers these
prologues and stack loads.

`tests/frame_hook_abi_probe.S` assembles three offline whole-call wrappers.
Each saves the incoming argument registers, r4 and original LR, then reserves
16 outgoing-argument bytes: total additional stack is **40 bytes**, preserving
eight-byte alignment. It copies exactly 1/3/2 original stack words, invokes
an entry helper, keeps its tracking ticket in callee-saved r4, restores r0-r3,
calls an original-function stand-in, and invokes exit(ticket, result) while
retaining the original result for the caller. The three wrappers total
126 instruction bytes before helper code, veneers or displaced instructions.

This call structure also encloses the notification's successful tail call:
the original function restores the wrapper's return LR before branching to
the writer, so that writer returns to the wrapper's exit processing. Error
returns take the same wrapper continuation. This reasoning assumes ordinary
returning stock paths; fatal loops cannot be made into balanced exits.

The assembly is not linked into production and deliberately leaves helper
and original targets unresolved. Installing an entry branch and then calling
that same patched entry would recurse: eventual targets must be verified
displaced-instruction trampolines, or all proven call sites must be redirected
while original entries remain intact. Neither patch strategy is implemented.
Instance filtering, ticket/critical-section implementation, exact successful
return interpretation and caller stack headroom remain required. Forty bytes
is wrapper overhead only, not peak nested stack usage.

`tests/test_frame_hook_abi.py` compiles Cortex-M3 Thumb assembly, checks call
relocations/prologue/epilogue and exact stack reads, and models stack forwarding
arithmetic. It is not CPU emulation, a complete ABI verification, or live
execution. No firmware image or device state was changed.

## Offline admission guard prototype

`firmware/tt-frame-admission.h` introduces a 12-byte state prototype:
stock-active count, custom-active flag, and sticky poison flag. It is not
included in production firmware. This is an alternative to making stock
senders wait on a new mutex: count complete stock-frame lifetimes and refuse
custom admission whenever any are open. Stock sleeps and unlocked ring-copy
windows remain covered because the count is retained across the whole frame.
Multiple stock entries are counted rather than mistaken for idle on the
first exit. This does not add stock-versus-stock serialization or establish
that stock currently needs it.

Custom begin, geometry/free-space check, bounded 16-byte copy, publication,
and end would require ONE externally enforced non-preemptible interval.
The state transitions alone are not atomic. No source reads, stock blocking
writer calls, notification/scheduler kicks, or waits may occur inside that
interval. Kick follows publication after leaving it; the reader's request
and completion ownership must already be established. Interrupt masking,
memory ordering, aggregate duration and consumer compatibility remain to be
proved rather than implemented by this header.

Any stock-frame error conservatively poisons future custom admission even
if the error might precede publication. Custom acceptance must be exactly
zero or 16 bytes; any other count poisons. Underflow, counter saturation,
or stock entry during custom ownership also poisons. Poison does not forbid
subsequent stock tracking and cannot be cleared by success. There is no
reset/reconnect API. Zero initialization requires a proven idle installation
epoch, not attachment midway through a stock frame. No timeout clears the
stock-active count.

Integration still must cover all relevant stock entries, every normal/error
return and the notification tail call, plus teardown invalidation. Entry
failure is an invariant violation, not permission to skip stock behavior or
emit an untracked frame; the hook must disable custom service and preserve
stock semantics. The prototype cannot detect a missing/double hook pair
that happens to leave a plausible count. Hook ABI, exact return-value
interpretation, producer coverage, startup and placement remain gates.

`tests/frame_admission_test.c` exercises the actual C transitions, nested
stock lifetimes, zero/full/partial custom acceptance, sticky errors,
underflow, saturation and serialization violations under UBSan. The new
pytest wrapper plus producer-exclusion, reply-router, ID-policy and read
lifecycle suites pass six tests. These are host logic tests, not an ARM
concurrency proof. No device traffic or installable image was produced.

Offline stock-image audit, 2026-08-30. No device calls or firmware changes.
This follows the hidden-copy counterexample in PHASE6-DSP-TRANSMIT-BOUND.md.

## Recovered boundaries

The defined direct references to header builder `0x1008249a` comprise three
callers. These enclose complete frames on the inspected proxy path:

| Entry | Frame construction | Exit considerations |
| --- | --- | --- |
| `0x100824cc` | Header plus supplied fixed prefix, no trailing payload | Common pop/return at `0x100824f8` |
| `0x100824fa` | Header/prefix then source-reader payload in chunks of at most 128 bytes | Success and errors join at `0x10082572` |
| `0x1008257a` | Notification ID `0xffffffff`, header/prefix then caller-supplied payload | Success restores its frame and tail-branches at `0x100825b8`; errors return at `0x100825c2` |

The common header builder sends the eight-byte header, then optionally a
prefix. It does **not** enclose the trailing streamed/notification payload.
Putting ownership only around `0x1008249a` would leave those frames open.
The byte-write adapter `0x10082488` has four defined direct users: the two
header/prefix calls, the streamed chunk call, and the notification tail branch.
The streamed helper validates source-reader length and destination-write
length, returning -24 and -25 respectively for a short result. Negative
source/write errors propagate. Header/prefix errors may already have sent
bytes; none of these returns establishes frame rollback.

Raw `0x100825b2..0x100825bb` restores SP/registers/LR then branches without
link to the byte-write adapter. An epilogue-only hook at `0x100825c2` cannot
release a successful notification's ownership. An outer trampoline retaining
the original caller's return address could potentially cover the tail call,
but requires a complete Thumb ABI, stack, relocation and unwind-path audit.
No such trampoline is implemented here.

## What this enables, and what it does not

These three boundaries are a concrete candidate for a shared **whole-frame**
ownership protocol instead of guessing from ring occupancy. Stock senders
would retain ownership across all writes belonging to a frame; custom
submission would acquire that same ownership nonblockingly and retain its
request/result identity independently through completion. This is a design
direction, not a proven installation plan or permission to inject traffic.

Required next checks:

1. Resolve every proxy-vtable entry's path to these wrappers, including
   indirect calls, alternate stream users, and source-reader reentrancy.
2. Identify caller tasks and lock ordering. Holding a new owner while a stock
   full-ring write sleeps must not prevent its consumer/completion task from
   freeing space. The same task must not block on its own ownership.
3. Define failure handling after any published prefix. Releasing ownership
   and accepting another frame after a partial failure is not automatically
   safe; request expiry cannot repair the DSP byte stream.
4. Audit the notification tail-call path and every return before adding
   interception code, then prove state/code placement and rollback.

Known limitation of the reference search: Ghidra reports zero references to
the stream-writer entry `0x1000a32e..0x1000a32f`, despite its independently
verified vtable pointer. Therefore reference counts are **not exhaustive
producer coverage**. The three-wrapper result covers defined direct proxy
calls only; it does not yet prove all device producers participate.

## Evidence and verification

Generated read-only from the existing image-0 element-map project:

- `evidence/derived/firmware/phase6/proxy-frame-boundaries.txt`
- `evidence/derived/firmware/phase6/proxy-frame-boundary-instructions.txt`
- `evidence/derived/firmware/phase6/proxy-header-direct-users.txt`
- `evidence/derived/firmware/phase6/proxy-write-direct-users.txt`
- `evidence/derived/firmware/phase6/stream-writer-entry-users.txt`

`tests/test_tx_producer_exclusion.py` additionally pins the three header-call
instructions, streamed exit, and successful notification tail epilogue to the
SHA-verified stock image. This verifies instruction identity, not functional
correctness of a not-yet-written hook. Phase 6 remains incomplete.

## Complete inspected proxy-table coverage

The 26 entries at `0x140100dc..0x14010144` (half-open) were read as
little-endian **32-bit Thumb pointers**. Constructor `0x1008299c` installs
this table using literal `0x100829ac`. The generic `DumpPointerTable.java`
script uses eight-byte entries and is unsuitable here; this audit uses raw
bytes and the method instructions instead.

Each of the 24 outbound entries reaches one of the three frame builders.
This establishes coverage of this specific proxy table, including its indirect
dispatch entry points, not coverage of every possible stream producer.
Opcodes below are hexadecimal raw protocol selectors, not new semantic names.

| Table offset | Method (Thumb bit cleared) | Opcode | Frame builder |
| --- | --- | --- | --- |
| 00 | 1008297a | 01 | streamed 100824fa |
| 04 | 10082952 | 18 | streamed 100824fa |
| 08 | 10082930 | 25 | fixed 100824cc |
| 0c | 1008290e | 26 | fixed 100824cc |
| 10 | 100828e6 | 03 | streamed 100824fa |
| 14 | 100828c2 | 24 | fixed 100824cc |
| 18 | 1008287c | 02 | fixed 100824cc |
| 1c | 10082856 | 23 | fixed 100824cc |
| 20 | 100828a0 | 04 | fixed 100824cc |
| 24 | 10082832 | 05 | notification 1008257a |
| 28 | 1008280e | 06 | notification 1008257a |
| 2c | 10082792 | 08 | fixed 100824cc |
| 30 | 1008276a | 07 | fixed 100824cc |
| 34 | 10082746 | 09 | notification 1008257a |
| 38 | 10082724 | 0a | fixed 100824cc |
| 3c | 10082700 | 0e | fixed 100824cc |
| 40 | 100826e0 | 0f | fixed 100824cc |
| 44 | 10082666 | — | receive; no outbound frame |
| 48 | 10082646 | 22 | fixed 100824cc |
| 4c | 10082624 | 0b | fixed 100824cc |
| 50 | 10082600 | 0c | notification 1008257a |
| 54 | 100825de | 0d | fixed 100824cc |
| 58 | 100827ec | 21 | notification 1008257a |
| 5c | 100827ca | 20 | fixed 100824cc |
| 60 | 100827b4 | — | optional proxy+8 callback (batch/kick path) |
| 64 | 100825c8 | 10 | fixed 100824cc |

Counts: 16 fixed, 5 notification-payload, 3 streamed, 1 receive, 1 callback.
The fixed builder can itself send notification IDs; "notification" in the
builder column distinguishes the separate trailing-payload routine, not all
messages whose ID equals `0xffffffff`.

Every outbound method first calls identity thunk `0x100825c6` (`bx lr`),
then constructs arguments and calls its frame builder. No method in this
table supplies a whole-frame mutex. Receive and batch callbacks must **not**
be indiscriminately wrapped in a new outbound-owner lock: receive is needed
for replies, while callback dependencies still require their own audit.

New evidence: `proxy-vtable-coverage-bytes.txt` and
`proxy-vtable-method-instructions.txt` under the Phase 6 evidence directory.
Remaining producer-coverage work is now specifically alternate stream users
and streamed-source callback reentrancy; the outbound entries of this table
are accounted for. Lock ordering, ABI/placement and failure recovery remain
unproved, so this does not authorize a firmware patch or live send.

## Source-reader contract and selection-lock scope

Raw instructions at `0x10082470` resolve the streamed read callback to the
source object's **vtable slot zero**, preserving the requested length in r4.
Negative results propagate; any nonnegative result different from the request
becomes **-41** at `0x10082482`. Thus the outer streamed helper's nominal
-24 short-source branch is not reached for a conventional short return
through this adapter: it sees the already-negative -41 and propagates it.
The earlier description of -24 describes the outer branch, not the effective
short-read error of the complete path. Neither error proves that no header
was transmitted beforehand.

Payload selector `0x10081d38` uses context `0x10008974` and locks context+16,
seeks/reads the index entry, seeks to the payload, then stores the shared
stream pointer to the caller and **unlocks before returning**. The lock does
not span subsequent streamed reads. Its two defined direct callers are model
selection `0x10082bd4` and initialization `0x100832da`; the latter selects
payload zero before proxy slot+4 (opcode 0x18). These callers perform other
work between source selection and sending. A new frame lock acquired only
inside `0x100824fa` would therefore not protect source selection plus all
reads as one transaction. This is an exclusion requirement, not evidence
that stock callers race in normal operation.

The selector also branches directly to its return on negative seek/read
results after acquisition, without passing its successful unlock. This is
a statically visible error-path concern, not an observed device failure;
do not deliberately trigger an invalid source as a lock/recovery test.

Initializer `0x100833fc` calls `0x10081cdc` with its incoming source argument.
That moves the remaining source-identity investigation to the caller of
`0x100833fc`: the current evidence does not yet identify the actual source
read implementation or prove it cannot reenter DSP sending. Do not treat
the virtual read adapter itself as a memcpy-only implementation.

New artifacts under the Phase 6 evidence directory: `streamed-source-reader.txt`,
`streamed-source-selection-callers.txt`, `payload-stream-init-callers.txt`,
`source-selection-lock-instructions.txt`, `stream-reader-adapter-instructions.txt`.
Instruction regression pins the adapter's virtual dispatch/error conversion
and selector's stream-return/unlock sequence to the stock image.

## Actual payload source: sector-backed stream

The startup caller `0x100801a0` constructs the source at **0x10007a64**
using `0x1000c6d4(source, 0, 0, 0x8001)` and passes that same source as
argument zero to `0x100833fc`. The constructor obtains a buffer through
`0x1000c7d4`, sets a one-sector cache (512 bytes), installs vtable
**0x1000c748**, and initializes the sector through `0x1000c58e`.
The four inspected vtable pointers are Thumb `1000c67f`, `1000c625`,
`1000c5c7`, `1000c571`; slot zero is therefore read entry **0x1000c67e**.
The bytes following those four entries are instructions, not extra methods.

That reader copies from `source.buffer + source.cursor` through memcpy
`0x100809e2`, then advances the cursor. On reaching the end of the cache it
calls `0x1000c58e` for the next sector **before** decrementing the remaining
requested length. Consequently even a read ending exactly on the cache
boundary reloads the next sector before returning. The reader is not a
bounded memcpy-only callback. A reload failure can be returned after the
requested bytes were already copied into its caller's buffer; on the DSP
streaming path that buffer is not submitted when the read result is negative.
Previously submitted frame header/prefix/chunks remain a separate concern.

Reload `0x1000c58e` calls `0x1000d184` if the dirty flag is set, clears the
flag, then reads through `0x1000d09c`. Only on nonnegative read does it
update the sector and mask the cursor with 0x1ff. Source-reader reentrancy
and blocking analysis is thus narrowed to these lower storage paths, not
an arbitrary virtual callback. No direct DSP-send call appears in the
inspected read/reload bodies, but their lower callees remain to be audited
before claiming that the complete path has no such dependency.

Evidence: `payload-source-root-callers.txt`, `payload-source-root-instructions.txt`,
`payload-source-constructor.txt`, `payload-source-constructor-instructions.txt`,
`payload-source-vtable.txt`, `payload-source-read-path.txt`, and
`payload-source-methods.txt`, all in the Phase 6 evidence directory.
Regression pins the source literal, vtable read pointer, memcpy and
reload-before-remaining-decrement sequence against the stock image.

## Storage wait/completion dependencies

`0x1000d09c` (read) and `0x1000d184` (dirty writeback) acquire the shared
storage mutex, check device state through `0x1000cbb8`, prepare DMA through
`0x1000c890`, issue commands through `0x1000c980`, then release the mutex.
The state check repeatedly issues status commands until the extracted state
equals four, or an error occurs. DMA preparation includes an unbounded
hardware-bit polling loop. Neither is a bounded USB-handler operation.

The command routine calls `0x1008446a -> 0x1001657a`, waiting on notification
**0x100086e0** without a per-request deadline at this callsite. Completion
routine **0x1000c80c** uses the same notification via
`0x1008446e -> 0x100165ce`; it also acknowledges hardware status, saves it at
**0x10000368**, and clears the command interrupt mask. The command routine
reads that saved status after waking. Completion wraps this sequence with
the interrupt-state save/restore thunks. Its Thumb entry pointer is present
at **0x10008f58**. This is stronger evidence than a name-based callback guess.

No DSP proxy send, work-queue acquisition or source selection occurs in the
inspected completion body. The identified source read therefore has a
separate storage completion path, rather than an observed dependency on a
DSP reply. This does not prove absence of indirect scheduler dependencies
or establish every caller's lock ordering. In particular, a future frame
owner must leave interrupts, scheduling and the storage completion path
operational while a stock sender sleeps; wrapping the whole send in an
interrupt-disabled region is invalid. A custom USB request must still use
nonblocking admission rather than invoke these storage-backed stock sends.

Evidence: `source-storage-transfer-path.txt`,
`source-storage-transfer-instructions.txt`, `storage-completion-dependencies.txt`,
`storage-command-instructions.txt`, `storage-irq-prefix.txt`,
`storage-notification-thunks.txt`, and `storage-completion-entry-users.txt`.
The exploratory `storage-interrupt-registration.txt` actually covers pin
configuration, not registration; do not use its filename as proof of IRQ
registration. `storage-notification-users.txt` contains no scalar hits and
is not an exhaustive reference result. The wait/signal literals and entry
pointer are pinned in the stock-image instruction regression.

## Shared stream implementation, distinct instances

The constructor `0x1000ac70` has three defined direct callers, not just the
DSP proxy constructor. The other two instantiate **different objects**:

| Constructor caller | Stream instance | RX/TX capacity | Open selector |
| --- | --- | --- | --- |
| 100829ec | 10003f7c (DSP context+1c) | 128 / 512 | initially 0 |
| 10087600 | 10005b18 | 512 / 256 | ed |
| 100878a0 | 1000645c | 512 / 256 | ef |

Selectors are raw values, not an asserted service naming scheme. Other
instances share the stream writer implementation/vtable but not the DSP
ring. A global writer/vtable patch would affect them too; any future low-level
guard must identify the intended stream instance, not just the function
address. Their existence is not proof of extra producers on the DSP instance.

DSP binding helper `0x10082a50` opens its embedded stream at proxy+0xc and,
on success, tail-calls `0x100829b0(proxy, stream, result_pointer)`. That helper
stores the stream at proxy+4 and reads the initial four-byte response; it
does not send an extra proxy frame. Raw instructions recover this helper's
entry independently of Ghidra's caller attribution to `0x100833b6`, whose
decompile merges the tail-called code. This avoids mistaking a read-side
binding operation for an uncovered writer.

This narrows the alternate-producer audit but does not complete it: arbitrary
computed/aliased uses of the DSP instance still require tracing. Scalar
searches for its absolute address do not find all context-relative uses.

Evidence: `stream-constructor-all-callers.txt`, `proxy-stream-binding.txt`,
`alternate-stream-one-literal.txt`, `alternate-stream-two-literal.txt`, and
`proxy-binding-boundary-instructions.txt`. Static tests pin both alternate
instance literals and the binding tail branch. No shared vtable or device
state was changed.

## Ring-level cross-check and connection lifetime

Defined direct calls to the ring-copy helper `0x1001468e` lead only to the
known stream writer `0x1000a32e`. The underlying chunk helper `0x100145b8`
likewise has only that ring-copy helper as a defined direct caller. This
independently supports the outbound path map without claiming that a static
reference list covers computed calls or inlined memory stores.

There is another ring-producer interface: span getter `0x100146d4` and
commit helper `0x1001474c`. Both have one defined direct caller, the stream
service routine `0x1000a56e`, at `0x1000a780` and `0x1000a7a8`. The recovered
service path passes **stream+0x30 (RX)**, copies incoming scatter data, then
commits it. It is not an alternate write into **stream+0x50 (TX)**. A guard
on generic ring primitives would therefore risk affecting incoming replies
as well as outgoing messages. Keep that service path outside an outbound
frame-owner lock.

Context-accessor callers also expose a lifecycle path separate from frame
construction: `0x100833e2 -> 0x10082a96` clears the proxy stream binding
through `0x100829d6`, then invokes `0x1000ad5c` on the embedded stream.
`0x10083458` calls this path before clearing the reply-loop flag and stopping
its task. Consequently covering the three send wrappers is not sufficient
for lifetime safety: custom admission/result ownership must invalidate on
connection close/rebind, and must not retain a supposedly live stream solely
because its fixed SRAM address is unchanged. Exact teardown interleaving and
the behavior of `0x1000ad5c` remain the next audit target.

Evidence: `ring-producer-direct-callers.txt`, `direct-span-publish-callers.txt`,
`receive-ring-direct-write.txt`, `dsp-context-accessor-callers.txt`, and
`proxy-close-path.txt`. Tests pin the incoming span/copy/commit callsites;
these are instruction-identity checks, not a proof of exhaustive producers
or a passed connection-lifetime gate. No live traffic or firmware changes.

## Teardown ordering and local invalidation

`0x10082a96` first calls `0x100829d6`, which clears proxy+4, then calls
`0x1000ad5c` on the embedded stream. The outer wrapper returns zero without
propagating the close result; its return alone cannot establish clean teardown.

Raw close instructions show an initial draining flush `0x1000a2d2(stream,1)`
when state is 3, followed by the stream mutex. State 3 transitions to 0xb;
state 7 transitions to zero; negative state is reset to zero. The active
close path schedules selector 2 through `0x1000a22a` and waits through
`0x1000a1a8(stream,3)` until state/flags and outstanding work permit exit,
or state becomes negative. It then unlocks and calls `0x1000a188` (still
requiring separate cleanup analysis). Close is not a bounded cancellation
primitive, and binding-null is not proof that in-flight work has drained.

The offline read lifecycle now has a terminal local disconnect operation,
to be called at the start of invalidation under the same serialization as
admission/replies. It clears stale result storage, preserves ID high-water
and existing SEND_FAILED, and cannot reopen itself. This prevents a future
adapter from accepting a late completion merely because a fixed stream
address still exists. It does not provide the still-missing teardown hook,
peer cancellation, drained-work proof, or new-epoch initialization.

Evidence: `stream-teardown-contract.txt`, `stream-teardown-instructions.txt`.
Actual-C disconnect regression covers all lifecycle phases and repeated/late
operations. Production firmware and device remain unchanged.

## Close tail versus reopen: no automatic epoch proof

`0x1000a188`, called after close releases the mutex, consists only of stores
of `0xffffffff` to stream+0x1d8 and stream+0x1cc. It disables service timers;
it does **not** unlink work, flush callbacks, clear rings or destroy requests.

The draining flush `0x1000a2d2(stream,1)` tests ring helper `0x10014524` on
TX, i.e. **published minus dispatched**, not dispatched minus released.
Its successful return is therefore not by itself proof of lower-transport
completion, much less DSP reply completion. The later close state machine
has additional conditions; none should be replaced with the flush result.

Reopen `0x1000ab5c` acquires the stream mutex, requires state zero or converts
a negative state to zero, then calls `0x1000a28e`. That helper resets both
RX and TX rings through `0x10014538`. Reopen also resets flow/flag fields,
sets the connection selector, initiates connection work and waits for state
3 or a negative error. It can block; it is not an EP0 reset helper.

This locates the local ring-reset boundary but does not prove that all old
DSP replies or retained transport descriptors are excluded from a new
connection. Keep `tt_read_disconnect` terminal and retain burned IDs; do
not add automatic reinitialization based on ring zeros, stream address,
the binding-null interval or the outer close wrapper's zero return. The
remaining epoch proof concerns connection identifiers and late packet
acceptance, not an undiscovered callback cleanup in `0x1000a188`.

Evidence: `stream-post-close-cleanup.txt`, `stream-post-close-instructions.txt`,
`stream-reopen-ring-reset.txt`, `stream-reopen-instructions.txt`,
`stream-reopen-reset-helpers.txt`, `stream-reopen-reset-instructions.txt`.
Stock-byte tests pin the timer-only helper and both ring-reset calls. No
reopen or close command was sent to the device.

## Packet selector is not a proven reconnect generation

Raw `0x10009ef2` is a **composition helper**, not a generation allocator:
it reads a halfword at argument0+0x14, retains its high byte, and ORs in
the low byte of argument1. There is no increment, entropy source, or state
write in that function. Its decompiled name/return type must not be used
to claim fresh connection identity.

On receive, `0x1000a692..0x1000a69c` compares the parsed halfword with
stream+0x1a8 and skips processing on mismatch. The comparison is bypassed
when stream state is zero and flag +0x1c6 bit zero is set. For packets with
the tested header bit zero, `0x1000a6b0..0x1000a6c0` additionally requires
the low-eight-bit sequence difference to be one and stores the new sequence
at +0x1c5. The connection-handshake branch instead installs the received
sequence and selector, with additional state checks. These are real packet
acceptance conditions but not proof of old-packet exclusion across reopen.

The reopen selector is passed through `0x1000a2a4` into stream+0x1a8 and
route setup `0x10009fe2`. That setup resolves a route via `0x10009cf8`, then
stores a truncated selector and route pointer; no monotonic generation is
visible in this inspected layer. The known DSP connection caller passes
selector 0x110. Repeating the same selector is not a new DSP request epoch.

Therefore the prototype must retain its terminal disconnect behavior and
must not zero its high-water ID on reconnect. A future reconnect feature
needs stronger evidence from route ownership, sequence initialization and
late-packet/completion exclusion. These findings do not claim that stock
reconnect accepts stale packets—only that the currently inspected checks do
not prove it cannot.

Evidence: `connection-identity-allocation.txt` (name is exploratory),
`connection-selector-helper-instructions.txt`,
`connection-packet-selector-instructions.txt`, and `connection-route-lookup.txt`.
The earlier `connection-receive-identity-check.txt` stops before the actual
comparison and is not sufficient evidence for it. Instruction tests pin the
composition helper, selector comparison and sequence check to stock bytes.

## Route lookup resolved; first-reader dependency boundary

`0x10009cf8` resolves through `0x10009b0e`. Raw instructions show a table
lookup, not allocation: entries are eight bytes (u16 key, u16 ignored-bit
mask, u32 result). Matching is `(selector & ~mask) == key`; among matches
the smallest **numeric mask** wins, with the earlier entry retained on ties.
Do not describe this as a longest-prefix or greatest-popcount match without
additional restrictions on the table. The loop runs over owner+0x24 entries
from owner+0x20 while interrupt state is saved/restored. It clears and then
writes only the supplied result pointer; it creates no fresh generation.

Evidence: `connection-route-selection.txt` and
`connection-route-selection-instructions.txt`. The table-read/match/selection
instructions are included in the stock-byte regression.

This closes the current identity-helper investigation: none of the traced
composition, route lookup, binding or ring-reset helpers establishes a fresh
request-ID epoch. Further reconnect support remains required for the full
goal, but **automatic ID reuse is not required for the first bounded reader**.
Keep the first reader within one validated connection, never reuse IDs,
invalidate permanently on disconnect, and refuse exhaustion. That preserves
the goal's safety gates without requiring a speculative reset mechanism.

Return implementation work to the actual first-reader dependencies:
shared frame ownership covering stock and custom producers; ID reservation
against stock owners; pre-completion reply interception; bounded admission
and kick; proven code/state placement; and a live-validation candidate.
These remain unpassed. The route result is not permission to send a guessed
command, nor does this staged reader replace the later reconnect/features goal.
