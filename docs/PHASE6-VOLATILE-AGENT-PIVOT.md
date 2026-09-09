# Phase 6 architecture pivot: minimal loader and volatile agent

Date: 2026-08-31

Status: accepted planning decision; no firmware or device state changed.

## Decision

The project will not continue trying to fit the entire read/completion/fault
diagnostic system into fragmented permanent firmware gaps. The existing work
proved important USB, SHARC publication, ownership and rollback behavior, but
the remaining permanent components are too large and too coupled to justify
further placement churn.

Permanent firmware will contain a minimal USB loader. A native Rust client will
upload a hash-pinned, versioned second-stage agent into one proved executable
RAM window. Discovery and experimental control will be implemented as
replaceable agent modules.

## Why this resolves the size constraint

- Permanent space pays only for upload validation, lifecycle and fail-safe
  teardown, rather than every diagnostic and control feature.
- Mutually exclusive experiments reuse the same volatile window.
- Existing 648-byte dispatch and 1488-byte fault-service components can become
  optional modules instead of requiring contiguous permanent gaps.
- The SD card remains persistent storage and rollback media; it is not treated
  as executable RAM.
- `0x2000dc00..0x20010000` remains excluded because stock updater traffic can
  use it. `0x20004000..0x2000c000` remains excluded because it is not physical
  LPC1820 RAM.

## Permanent loader contract

The loader should expose only:

1. `LOADER_INFO`
2. `AGENT_BEGIN` with exact length, ABI version and digest
3. sequential `AGENT_CHUNK` into the single allowed window
4. `AGENT_VERIFY`
5. `AGENT_START` at the linker-defined entry only
6. `AGENT_STATUS`
7. `AGENT_STOP`

It must reject arbitrary destinations, arbitrary execution addresses, MMIO,
flash/SD writes, overlapping sessions, stale generations and an agent whose
digest or ABI does not match. Reset must leave no active agent.

## Agent contract

The first agent is deliberately harmless: capability reply, heartbeat, bounded
buffer transform and clean exit. Later agents may add read-only snapshots,
OUT attribution, SHARC mailbox handling and finally narrowly bounded control.

The shared mailbox contains fixed magic and ABI version, generation, owner
state, command/reply sequence, heartbeat, status and last fault. The loader
owns activation and teardown; the agent never edits the persistent image.

## Ordered proof gates

1. Measure the smallest loader implementation against current permanent gaps.
2. Prove one exact RAM window is physically present and unowned in all required
   normal modes.
3. Prove instruction fetch and cache/barrier behavior with a no-op agent.
4. Prove timeout, malformed upload, crash, disconnect, stop and reboot paths.
5. Prove repeated agent replacement without an SD-card swap.
6. Port only the read-only modules needed for output/mute/clean-path discovery.
7. Begin bounded volatile writes only after per-field rollback tests exist.

## Retained evidence, not discarded work

The retained lifecycle, Root five-control policy, OUT attribution checker and
420-case IRQ/containment/service suite remain the behavioral oracle for agent
modules. Their linker independence is especially useful now. The architecture
pivot changes where they run, not the correctness requirements they proved.

## Success criterion

Phase 6 ends when Linux can upload, run, query, stop and replace a read-only
agent repeatedly while USB playback/capture, guitar, Bluetooth and normal boot
remain healthy, and when the first bounded modules expose the state required
for Phase 7 output, mute, clean-path and tone experiments. It does not end by
placing every diagnostic permanently.
