# Stock work-queue handoff constraints

Offline source evidence; no work item was created or scheduled live.

The stock initializer 0x10084516 defines a 16-byte work-item prefix: two
intrusive list links, owner pointer at +8, callback pointer at +0xc.
Scheduler 0x10084524 enters a short interrupt critical section, checks the
first link for zero, appends an unlinked item to owner+0x1c, and signals
owner+0xc. A linked item is not appended again. This is coalescing, not a
counted queue of independent requests: success does not mean a new callback
execution has been reserved for every submission.

Worker 0x10084502 waits on the owner notification then tail-calls
0x100844c6. Its raw instructions show it acquiring owner+4's mutex, popping
an item in an interrupt critical section, invoking item+0xc **while still
holding the owner mutex**, then releasing that mutex and looping. A callback
that waits for another item on the same queue prevents that item from being
dispatched. Moving a blocking DSP call from EP0 to this queue is therefore
not automatically a deadlock fix; transport/reply dependencies must be
assigned to their actual queue owners first.

The drain loop has no item-count/time budget. A callback which immediately
requeues itself can keep the worker draining indefinitely. A busy-polling
mailbox callback must not use unconditional self-requeue as a retry scheme.
Queue scheduling itself signals through the previously traced task-list
scan, so its complete worst-case behavior is not established merely by
the constant-size list insertion.

Follow-up: PHASE6-DSP-TRANSMIT-BOUND.md now bounds that scan to 16
comparisons under intact regular-task-list invariants and pins the
PendSV-request wrapper. This closes the list-size question, not a
wall-clock deadline or the worker's unbounded drain/requeue behavior.

A possible future mailbox must have separate request/generation/completion
state, serialize submissions, distinguish queued from executing ownership,
retain payload storage until completion, and return promptly from each work
callback. Neither the item's first link nor a scheduling return value is
sufficient to decide whether its payload may be overwritten.

Next evidence needed: map the concrete stream work item's owner to its
worker task and the router/reply dependencies, then establish an event-driven
retry/wakeup path. The pending task snapshot can help identify task wait
states but does not itself read arbitrary queue objects or authorize writes.

Evidence under `evidence/derived/firmware/phase6/`:
`work-queue-construction.txt`, `work-queue-consumer-callers.txt`,
`work-queue-dispatch-instructions.txt`, `work-queue-list-pop-instructions.txt`,
`work-item-unlink-instructions.txt`. These refine the earlier scheduler map
in PHASE6-HARDWARE-MAP.md; they do not complete a live Phase 6 decoder gate.

## Concrete DSP stream owner resolved

Initialization literals and constructor stores now connect the stream work
item to the existing message-router queue:

1. 0x100801a0 passes endpoint **0x1000886c** as the second argument of
   DSP context constructor 0x100833fc (literal 0x10080210).
2. The context/proxy constructors forward it into stream construction at
   0x1000ac70. Raw instructions at 0x1000acc4..ce load
   `[endpoint+0x10]+0xc` as the owner passed to work-item initializer
   0x10084516 for stream+0x190.
3. Endpoint constructor 0x10009f00 stores its router argument at
   endpoint+0x10. Initializer 0x10009628 supplies router **0x10008840**
   and endpoint **0x1000886c** (literals 0x100096bc/c0).
4. Router constructor 0x10009c90 initializes its embedded work item at
   router+4 with owner **0x10000c9c**, supplied by the initializer literal
   0x100096b0. Work-item initializer stores owner at item+8, hence router+0xc.

Therefore the DSP TX work item at stream 0x10003f7c +0x190 =
**0x1000410c** is constructed with owner **0x10000c9c**. The router's own
dispatch item shares that owner. This is static constructor binding, not a
new arbitrary-pointer live read. The installed task snapshot independently
observed task 6 entry 0x100095d9 waiting at 0x10000ca8 = owner+0xc,
consistent with the mapped queue worker. DSP reply task 9 is separate.

**Handoff decision:** do not run stock blocking stream writes or a blocking
DSP request from a new callback on this queue. A full TX ring needs this
same queue's TX work to drain, and incoming router work also shares it.
Blocking the worker can prevent progress even though the final DSP reply
dispatcher is a separate task. An event-driven callback that never waits
remains a possible design; queue reuse alone does not solve producer
serialization or completion ownership.

New evidence: `dsp-context-constructor-callers.txt`,
`dsp-transport-owner-literals.txt`, `stream-worker-owner-binding.txt`,
`router-owner-literals.txt`, `router-owner-construction.txt`, with earlier
`task-registration-callers.txt` and `message-worker-literals.txt` preserving
the caller argument order. Live task evidence is recorded in
PHASE6-TASK-SNAPSHOT-INSTALL.md. No live queue mutation was performed.
