# Live hardware testing

Use these invariants when a firmware investigation reaches attached hardware.

## State and identity

- Record the exact USB identity, firmware version, boot mode, visible device
  state, and expected reply before each experiment.
- Distinguish normal, recovery, prepared-update, transfer, abort, and failed
  states. Re-enumeration alone does not prove a clean state.
- Assume a timeout may leave the device busy. Determine whether reset, abort,
  or power removal is required from code or evidence before proceeding.

## Read-only probes

- Bound address ranges and lengths at both the host and firmware boundary.
- Bind every response to its request with sequence, command, extent, and
  checksum fields where the protocol permits.
- Reject partial, replayed, stale, oversized, or internally inconsistent data.
- Avoid continuous polling while measuring timing-sensitive behavior.

## Volatile code

- Pin the accepted image hash and verify the load address, entry point, stack,
  runtime extent, and collision budget offline.
- Expose only named operations needed for the investigation.
- Journal any live state changed by a worker and verify restoration before the
  worker retires.
- Account for RTOS objects that survive task termination until reboot. A clean
  USB disconnect does not prove task resources were reclaimed.

## Persistent writes and flashing

- Create backups with atomic or create-new semantics, sync them, reread them,
  and verify hashes before allowing a write.
- Validate the current bytes before replacing them. Refuse unexpected state
  without writing.
- Tie confirmation to the exact candidate hash, device target, and operation.
- Preserve the official write order, chunk bounds, timeouts, and installed
  image selection unless evidence proves a required difference.
- Attempt an abort only when the current state and official behavior establish
  that abort is safe.
- Verify committed readback and successful normal boot. Retain the recovery
  journal until both checks pass.

## Stop conditions

Stop live testing and return to static analysis when:

- the same unexplained failure would require another identical device cycle;
- the next probe cannot distinguish the remaining hypotheses;
- expected rollback cannot be verified;
- a command changes unrelated behavior;
- observed state contradicts the current model;
- progress requires broader hardware access or authorization than the user
  supplied.
