---
name: evidence-driven-firmware-re
description: Reverse engineer embedded firmware, bootloaders, update clients, device protocols, and mixed-processor images using reproducible evidence and bounded hardware tests. Use for ARM, DSP, MCU, appliance, audio-device, and similar firmware investigations where incorrect writes can brick hardware.
---

# Evidence-driven firmware reverse engineering

Build a reproducible explanation and the smallest useful interoperable tool.
Keep proven behavior, inference, and speculation visibly separate throughout
the work.

## Start from artifacts, not guesses

Inventory every user-supplied firmware image, updater, driver, application,
manual, disk image, and live device. Hash immutable inputs before transforming
them. Record formats, architectures, offsets, checksums, signatures, versions,
and relationships between components.

Prefer static analysis of the official updater and applications when they can
answer a protocol question exactly. Do not spend repeated hardware cycles
guessing values already present in serializers, parsers, dispatch tables, USB
descriptors, symbols, or error handling.

Maintain an evidence ledger. Each material conclusion should state:

- the observation or decoded structure;
- the artifact, address, command, capture, or test supporting it;
- confidence and what the evidence does not establish;
- the next test that could confirm or disprove it.

When raw inputs are large or proprietary, retain them locally and publish only
source code, hashes, recipes, small derived manifests, and redistributable
measurements.

## Reconstruct the system before changing it

Map the complete boot and update chain, including processors, memory regions,
external storage, recovery firmware, image selection, integrity layers, and
state retained across reset or reconnect. Do not assume a removable disk or
one firmware archive contains every executable component.

Recover the official transport from both ends when possible:

1. host-side request construction, framing, retry policy, and timeouts;
2. device-side parsing, dispatch, bounds, state transitions, and replies.

Validate independent implementations against saved official wire vectors or
serializer fixtures before attaching hardware.

## Use evidence gates for live work

Begin with read-only identity and status operations. A live mutation requires
the user's authorization for that class of change and a specific reason it
advances the stated goal.

Before a firmware or persistent-storage write, require:

- a verified backup and tested recovery path;
- exact device, target, image, and version validation;
- all known nested integrity checks passing;
- an offline plan showing the complete intended byte or command delta;
- a confirmation bound to the selected file hash;
- bounded transfers, response validation, and a defined abort path.

Use the smallest reversible experiment that distinguishes competing
hypotheses. Preserve unrelated bytes exactly. A version string, inert marker,
read-only bridge, or volatile diagnostic is preferable to a large feature
payload when proving a new execution path.

Stop on malformed, stale, contradictory, timed-out, or unexpected responses.
Do not automatically retry a state-changing request unless the recovered
official protocol proves retry safety for that exact state. Do not request
another power cycle merely to repeat an unexplained failure.

For detailed live-test and recovery invariants, read
[references/live-testing.md](references/live-testing.md).

## Design diagnostic firmware as a constrained interface

Treat code space, stack, task slots, DMA ownership, interrupt context, and
retained RTOS state as scarce resources. Measure them rather than assuming
capacity.

Diagnostic bridges should expose named, bounded operations instead of general
memory or arbitrary call primitives. Include protocol versioning, exact
lengths, sequence or transaction identity, checksums, explicit capability
bits, and fail-closed parsing. Separate volatile diagnostics, persistent data
writes, and firmware flashing into different commands and confirmation gates.

If safe code space is insufficient, first look for an authenticated or
hash-bound loader that can stage a volatile worker into known RAM. Do not hide
an unbounded shell behind a friendly command name.

## Prove user-visible behavior independently

Do not infer signal quality, routing, or hardware state solely from a property
name or successful command reply. Measure the physical or digital result with
an independent reference path when the claim matters.

For audio devices, distinguish USB topology, internal DSP routing, analog
outputs, digital outputs, clock domains, converter configuration, and host
routing. Report the test level, channel map, sample format, clock assumptions,
latency method, rollback result, and limits of the measurement.

Reject a requested feature when the complete signal chain cannot provide it.
For example, changing USB descriptors does not establish a new sample rate if
the converter clock mode is fixed by board straps.

## Build the product surface after the protocol is proven

Keep the ordinary user path small: connection status, supported operations,
clear results, backups, recovery, and hardware limits. Put addresses, hashes,
failed experiments, disassembly notes, and phase history in linked technical
documents rather than the product README or primary UI.

Make read-only operations the default. Label volatile changes, persistent
configuration, preset writes, and firmware writes distinctly. Never persist
passwords, confirmation state, or transient authorization.

## Completion

Call a scope complete when the accepted features are implemented and tested,
recovery is documented, unsupported requests have evidence-backed limits, and
remaining work is clearly optional. Do not leave the public project framed as
an endless investigation when its intended user workflow is finished.

Before publishing, read [references/publication.md](references/publication.md).
