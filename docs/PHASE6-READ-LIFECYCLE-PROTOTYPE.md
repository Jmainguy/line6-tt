# Nonblocking scalar-read lifecycle prototype

Offline only, 2026-08-30. `firmware/tt-read-lifecycle.h` is deliberately
not included by any production firmware file or build script. It calls no
stock API, touches no device memory, allocates nothing and waits nowhere.
It models request ownership for a future bounded opcode-8/10 reader, not
volatile writes or their rollback. Phase 6 remains incomplete.

States: IDLE -> PREPARED -> INFLIGHT -> COMPLETE or EXPIRED. Partial or
otherwise non-exact admission produces sticky SEND_FAILED. Requests use
monotonically increasing IDs in 1..0xfffffffe; IDs are burned at prepare,
never reused, and wrap is rejected. This is per-owner uniqueness only.

An exact 16-byte admission is required. A late reply, duplicate reply,
wrong ID or positive error code cannot replace the stored result. Scalar
bits are copied into owned storage only after an external parser validates
the reply. The exact timeout tick rejects the reply. Unsigned elapsed
arithmetic handles clock wrap provided timeout and poll intervals obey the
documented half-range constraints. Partial admission remains sticky even
when reported at the timeout boundary.

No reset/peer-cancel API exists. In particular, SEND_FAILED cannot be cleared
by another prepare. Reinitialization requires a separately proven transport
epoch reset; this prototype does not supply one or make AIRCR safe.

Connection invalidation now has an explicit `tt_read_disconnect` operation.
It sets sticky DISCONNECTED, clears stored result/error, preserves burned
IDs, and rejects all subsequent admission, prepare and reply operations.
Existing SEND_FAILED remains sticky even across disconnect. The adapter
must invoke invalidation at teardown entry, serialized with admission/replies,
not wait for the blocking stock close to finish. No automatic reopen or epoch
reset is provided. Actual-C tests exercise disconnect from every state,
repeated disconnect, late success/error replies and admission lengths 0..32.
This logic remains unlinked and has no installed lifecycle hook.

## Actual-C verification

`tests/test_read_lifecycle.py` compiles `tests/read_lifecycle_test.c` with
C11, Wall/Wextra/Werror and runs it with a five-second timeout. The test
covers reserved IDs, invalid timeouts, in-flight replacement rejection,
reply-before-admission, wrong IDs, duplicates, preserved NaN bits, negative
errors, late replies after a new request, clock wrap/exact deadline, all
accepted-byte counts 0..32, sticky partial failure, and ID exhaustion.
Together with state/mode/property framing, nine tests pass.

An initial ASan/UBSan link attempt failed because the host's sanitizer
runtime libraries are absent. Sanitizer coverage is not claimed; the strict
ordinary C build and execution pass. No executable was run from the failed
build attempt.

## Required integration contract—not yet satisfied

- Serialize every lifecycle call. Transport admission plus its admission
  report must form one serialized action; no poll/prepare/reply may interleave.
- Establish bounded whole-frame transport admission and producer ownership.
  Do not substitute free-space observation for ownership or call the blocking
  stock writer from EP0.
- Reserve IDs against **all stock request owners**, not merely this object's
  high-water mark. No global-ID reservation hook is supplied here.
- Intercept matching replies safely and validate their exact scalar/error
  shape before calling the lifecycle. Do not put a pointer to this value
  buffer into stock pending nodes, whose late completion could overwrite it.
- Prove how late/duplicate replies from this owner are discarded without
  intercepting another owner's requests. Epoch reset must exclude old replies.
- Choose a verified monotonic clock, prove polling interval and execution
  context, and account for interrupt/task synchronization.
- Place state/code only in memory proven free for their entire lifetime.
  Existing monitor payload headroom does not establish room for this module.
- Preserve installed firmware and run deterministic build, static review,
  rollback and live stability gates before enabling any new device request.

This prototype settles local timeout/result behavior. It intentionally does
not claim to solve transport admission, reply routing or pending-node cleanup.
