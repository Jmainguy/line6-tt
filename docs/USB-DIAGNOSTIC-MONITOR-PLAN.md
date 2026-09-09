# USB diagnostic monitor execution plan

This plan turns the AMPLIFi TT investigation into an ordered custom-firmware
program. A phase is complete only when its stated evidence exists. Later-phase
experiments must not bypass an unmet safety gate.

## User priorities (2026-08-31)

Scope update (2026-09-09): the user reactivated alternate-rate work and chose
96 and 192 kHz as the targets, matching the Roland interfaces; 32/64 kHz and
the 44.1-kHz clock family are not implementation priorities. New board photos
identify the CS4272-CZZ, CS4392-KZZ and fixed 24.576-MHz oscillator. Both
converters support that clock at 256x/96 kHz and 128x/192 kHz. The official
board schematic subsequently proved both converters are hard-strapped in
standalone single-speed mode, so 96/192 kHz additionally require a reversible
rate-pin hardware modification; firmware alone cannot complete the transition.
Extra USB channels, arbitrary per-output routing and Bluetooth
repurposing remain deferred. See `PHASE10-BOARD-CLOCK-CONVERTER-INVENTORY.md`
and `RUST-CONTROL-APPLICATION.md`.

The primary control interface is native Linux USB, without requiring a phone
or Bluetooth app. Within the existing phase gates, prioritize output routing
and levels, then guitar mute and a measured clean amp/cab/effect-bypassed path,
then tone editing and preset selection. Defer Bluetooth-specific implementation
until these priorities advance; Bluetooth remains in the full Phase 10 scope.
Do not equate named outputs with independent physical buses or a bypass label
with measured uncolored audio. The uninstalled BTR1 snapshot work is parked;
see `RESUME-BLUETOOTH-SNAPSHOT.md` for its exact unfinished state.

Current Phase 6 architecture decision (2026-08-31): stop trying to make the
complete diagnostic/containment system permanently resident in fragmented
firmware gaps. Preserve that work as offline evidence and reusable second-stage
code. The permanent addition will instead be a minimal, rollback-safe USB RAM
loader. A Rust host will upload a versioned volatile agent into one explicitly
proved writable/executable RAM window. Hardware discovery and experimental
control then occur in the replaceable agent, not by repeatedly growing or
rewriting the boot image. See `PHASE6-VOLATILE-AGENT-PIVOT.md`.

The immediate gate is therefore not another device reboot and not placement of
the complete OUT IRQ dispatcher. It is an offline size/ABI definition for the
minimal loader followed by proof of one RAM execution window's ownership,
instruction-fetch/cache behavior, interrupt interaction, and reset lifetime.
No new image is authorized for installation until that narrower gate passes.

Phase 6 completion (2026-09-01): the corrected minimal loader is now
installed and the volatile architecture works. Repeated no-op replacement,
corrupt/partial upload recovery, rejected-command containment, host reconnect,
normal-reset erasure, simultaneous 48-kHz USB playback/capture, and the first
bounded read-only discovery agent all pass. See
`PHASE6-VOLATILE-AGENT-LIVE-RESULT.md`. On this exact post-reboot build the user
also confirmed normal guitar monitoring and phone Bluetooth playback both sound
great. The loader/runtime and minimum read-only discovery-module gate is closed;
Phase 6 is complete. Measured uncolored guitar response remains a Phase 9 gate.

The complete retained-lifecycle profile now links those ownership records, the
initial five-control Root policy, and the OUT identity checker together. The
policy was split across four already-bounded SPIFI gaps (72/104/124/90 bytes),
with no range expansion. The equivalent 208-byte checker fits at `0x1402df28`
and coexists with the optional 220-byte stale guard. Direct composed-image
execution passes and the submission table is consistently `0x20003ee8`.
This completed lifecycle work is retained as reference behavior and may be
linked into a volatile agent. It is no longer required to fit in permanent
SPIFI gaps before Phase 6 can advance.

The OUT dispatcher source no longer embeds the historical submission, event,
binding, status, fault, drain, receipt, or epoch addresses. Those software
records are linker-bound; only audited hardware/stock addresses remain fixed.
Its complete 420-case ARM IRQ/admission/containment/service suite passes after
the conversion. The service frame is explicitly bounded at 216 bytes in the
base variant (232 with shared flush, 240 with shared controller), and observed
composed stack use remains below the 704-byte task allowance. This makes the
dispatcher reusable as a second-stage module. Its former permanent-placement
requirement is retired; live use still requires the loader and RAM-agent gates.

## 1. Prove installation and rollback

- Resolve the missing UUE `BeginUpdate` acknowledgement using host and firmware
  evidence rather than speculative payload writes.
- Flash the byte-identical, pinned stock image through the native Rust updater.
- Verify normal boot, Tone+Tap recovery boot, and a second stock reflash.
- Record exact commands, hashes, USB state, versions, and recovery observations.
- Preserve the stock RecoveryCode image in every initial custom candidate.

Execution note (2026-08-30): the first complete lower-level stock-card write,
full physical readback, normal boot, and Tone+Tap recovery boot all passed. A
second complete rewrite was initially waived, but was subsequently performed
after removing the live-disproven v2 experiment. The pre-write card hash was
the exact v2 artifact `ca05d322...b0e2`; the guarded second write and complete
physical reread equal pinned stock `d4cb3f79...3422b`. The second normal boot
then passed USB identity, interface binding, stereo duplex 48-kHz/24-bit host
audio topology, and stock request-1 version 2.61. The second Tone+Tap boot also
passed protocol, product, six-image 2.61 inventory, teardown, and B+D LED
observation without any handshake, Begin, command 7, or payload. The user also
observed red, white, and pink master-ring states in recovery, then returned the
unit to normal mode, where USB identity and stock version 2.61 were reconfirmed.
Phase 1 is complete as of 2026-08-30. Connector-by-connector clean-path and
routing measurements remain correctly assigned to phases 6--10.

Gate: no custom image is installed until native stock install and rollback both
succeed, or an independently verified lower-level recovery method exists.

## 2. Map a safe monitor host

- Identify the normal-image initialization hook, request dispatcher, stream
  objects, RTOS task/thread ABI, watchdog/reset ABI, cache requirements, and
  integrity layers.
- Locate bounded executable space and RAM that do not overlap firmware images,
  stacks, heaps, DMA, USB buffers, DSP state, or recovery services.
- Select a USB command namespace that cannot be interpreted as updater/editor
  traffic.
- Produce exact original/patched disassembly and memory-range evidence.

Gate: every changed instruction and occupied byte has a documented purpose,
runtime address, original value, and rollback value.

Execution note (2026-08-30): comparative BOOTCODE disassembly proved that the
decoded primary object is a descriptor chain, not a contiguous mapping. Image
0 loads three elements at `0x10008ee0`, `0x10080000`, and `0x20001860`.
Consequently the callback decision is `0x1000b97c`, and the valid expansion is
the first element beyond its original end at `0x10016b1c`. Startup analysis
proved that the next `0x800` bytes are a process stack and guard, so the
stack-ceiling candidate extends
that element by 596 bytes, preserves 4,752 bytes of local SRAM headroom, and
leaves request `0x68` unchanged. Three earlier placements are retired. See
`PHASE5-FIRST-CANDIDATE-RESULT.md`.

## 3. Build the first read-only monitor

The first payload contains no arbitrary execution and no memory/register writes.
It implements:

- `PING`
- `GET_CAPABILITIES`
- `GET_FIRMWARE_INFO`
- `GET_HEALTH`
- `READ_ALLOWED_MEMORY`
- `RESET_MONITOR`
- `RESET_DEVICE`

Wire messages contain magic, protocol version, command, sequence, body length,
body, and CRC32. Responses additionally contain a status code. All lengths,
addresses, and reads are bounded. MMIO ranges with read side effects, flash
controllers, boot configuration, and unknown peripheral space remain blocked.

Gate: deterministic same-size firmware build, exact image diff, all integrity
checks, host protocol vectors, malformed-message tests, and static control-flow
review pass.

Execution note (2026-08-30): Phase 3 passes its corrected offline firmware gate.
The stateless request-`0x69` monitor implements all seven commands, restricts
reads to the two audited code/data ranges plus three explicit Cortex health
registers, and reserves the only write for a doubly explicit architectural
reset. The complete linked payload is 596 bytes at
`0x1001731c..0x1001756f`, with a 40-byte compiler-reported frame and 8-byte
wrapper frame. Actual-C host tests cover all command bytes, sequence
edges, lengths 0--64, boundary crossing, final/invalid blocks, CRCs, and guard
bytes; Python independently verifies pinned vectors and corruption cases. The
217,184-byte rebuilt image and all container integrity layers reproduce
deterministically (TMF `4fcb63ca...64f3`), with the secondary payload and
images 1--9 unchanged. Two earlier placements were live-disproven without a
custom request; their evidence is retained. See `PHASE3-READONLY-MONITOR.md`
and `PHASE3-COMPLETION-AUDIT.md`. The corrected replacement has not been installed and no
request `0x69` has been sent to it.

Safety correction (2026-08-30): the architectural AIRCR reset is live-disproven
as a reliable whole-TT reset. The host now refuses to issue it. See
`SOFTWARE-RESET-RECOVERY-AUDIT.md`; physical restart remains required until the
stock board-level reboot/RecoveryCode-selection contract is recovered.

## 4. Build the Rust monitor client

Add native commands:

- `monitor-info`
- `monitor-health`
- `monitor-read`
- `monitor-snapshot`
- `monitor-diff`
- `monitor-watch`
- `monitor-reset`

The client enforces 64-byte EP0 transfers, CRC/sequence validation, bounded
timeouts, explicit address policy, transcript logging, and machine-readable
snapshots. A mock transport covers fragmented messages, timeouts, stale replies,
CRC corruption, oversized replies, and device errors.

Gate: unit/integration/fuzz tests, strict lint, release build, and offline
firmware/client compatibility vectors pass.

Execution note (2026-08-30): Phase 4 is complete. The Rust client implements
all seven commands, strict response/address/snapshot validation, transcript
logging, and explicit device-reset confirmation. Mock tests cover short
fragments, timeout, stale replies, CRC corruption, oversize, device errors,
snapshot corruption, and range violations. Thirty-four Rust tests, strict
Clippy, release build, and firmware-generated compatibility vectors pass. See
`PHASE4-RUST-MONITOR-CLIENT.md` and `PHASE4-COMPLETION-AUDIT.md`.

## 5. Install and validate the read-only monitor

- Install once after Phase 1 succeeds.
- Verify monitor identity and health.
- Verify USB capture/playback, analog controls, normal boot, and device stability.
- Verify Tone+Tap recovery and stock rollback.
- Capture a complete baseline snapshot.

Gate: all checks pass without unexplained USB, audio, boot, or recovery changes.

Execution note (2026-08-30): the stack-ceiling artifact passed normal boot,
stock request 1, audio topology, monitor identity, architectural health, a
complete 175,168-byte bounded snapshot, and post-snapshot stock/health checks.
Phase 5 is complete. The installed monitor remains read-only; no custom write
or reset command was sent.

Bridge prerequisite note (2026-08-30): before Phase 6 hardware decoding, the
USB slot bridge v3 gate is complete. The request-`0x69`
payload binds the recovered resident SD APIs to immutable active-MainCode and
staging sectors, validates outer and both inner CRC layers, commits payload
sectors before the boot-visible header, and exposes bounded physical readback.
The Rust client enforces source/staged/post-commit SHA-256. The deterministic
bridge has been installed and used for physically verified in-place updates.
The latest committed envelope is `9f8e8d8d...c2b2b1`; it removes the
live-disproven editor-route experiment and adds one fixed 64-byte read at
runtime `0x10080000` to distinguish the two exact supplied USB companions.
After a normal restart, the command proved that image 0/1, not companion image
2/3, owns `0x10080000` in steady-state normal operation. This retires a
companion-slot USB-hook path and keeps subsequent work in the already bounded
MainCode slot. See `USB-SLOT-BRIDGE-V3.md`, `PHASE6-HARDWARE-MAP.md`, and the
Phase 6 candidate manifest.

## 6. Establish the minimal loader and volatile-agent platform

Phase 6 is now split into four ordered gates. The goal is to pay the permanent
space cost once, then iterate without SD-card swaps or repeated firmware
growth.

### 6A. Freeze the permanent loader ABI and size

- Reuse the existing request-`0x69` bridge and stock USB machinery.
- Keep only framed upload, bounded destination validation, image hash/CRC,
  version/capability query, start, stop, status, and recovery-safe teardown.
- Do not expose arbitrary memory writes or arbitrary call addresses. Upload is
  limited to one linker-defined window; start is limited to its validated
  entry point.
- Keep flash/SD commit, MMIO writes, clock changes, audio mutation, tracing,
  and the large OUT fault service out of the permanent loader.
- Define a small host/agent mailbox with generation, state, heartbeat, last
  error, command and reply ownership fields.

Gate: deterministic build, exact permanent-byte diff, measured code/data/stack
budgets, malformed-transfer tests, start/stop race tests, and stock rollback
remain green. The loader must fit audited permanent gaps without reclaiming
`0x2000dc00..0x20010000`.

### 6B. Prove one volatile execution window

- Prefer the audited AHB tail only if live bounded observations show no owner;
  otherwise audit a different real LPC1820 RAM bank. Never use the
  unimplemented `0x20004000..0x2000c000` interval.
- Prove exact capacity, alignment, write/readback, instruction fetch, Thumb
  entry, cache/barrier requirements, interrupt visibility, DMA non-overlap,
  task-stack separation, and behavior during USB audio, guitar, and Bluetooth.
- Prove that normal reset erases/deactivates the agent and that failed upload,
  failed validation, timeout, and agent fault return control to stock firmware.

Gate: a harmless volatile probe can be uploaded, executed, queried and removed
repeatedly while normal audio remains healthy; reboot returns to the unchanged
permanent loader/stock behavior.

### 6C. Build the Rust loader and versioned agent runtime

- Add host commands for agent upload, verify, start, capabilities, command,
  stop and status, with transcript logging and strict artifact hash matching.
- Give the agent bounded cooperative scheduling, heartbeat/watchdog, mailbox
  sequencing and an explicit stop/restore path.
- Use relocatable modules or a fixed linker map so large diagnostics can be
  exchanged rather than accumulated.
- Port the already-tested OUT attribution, lifecycle and fault components as
  optional agent modules; keep only modules required for the current
  experiment resident.

Gate: native and emulated tests cover corruption, stale generations, timeout,
agent crash, host disconnect, repeated replacement and stock-service
coexistence. A live no-op agent completes those cases without an SD-card swap.

### 6D. Add read-only hardware-introspection modules

Incrementally decode:

- CPU, interrupts, memory, RTOS tasks, queues, and heaps
- audio DMA and buffer topology
- ADC/DAC, digital-audio serial interfaces, and codec control traffic
- PLLs, clocks, dividers, and sample-rate state
- GPIO, analog muxes, relays, mutes, LEDs, buttons, and knobs
- USB descriptors, endpoints, and stream state
- S/PDIF and optical transmit state
- Bluetooth module transport, messages, profiles, and firmware boundary
- DSP services, routing tables, mixers, and effect-chain state

Gate: each decoder has a bounded read policy, static source evidence, and a
known-state hardware observation. Phase 6 completes when the loader/runtime is
stable and the minimum read-only modules needed to begin differential output,
mute, clean-path and tone discovery work live through the volatile agent. It
does not require every possible decoder or the large permanent dispatcher.

Current SHARC clock-routing checkpoint (2026-08-31): the strict host ABI for
fixed registers PCG_CTLA0/1, PCG_SYNC1 and SRU_CLK4 is implemented and tested
as request-0x69 command-0x2f (`SRU1`). It is deliberately not present in
packaged firmware yet: the LPC-side bridge cannot directly read SHARC IOP
space, and neither a fixed peer reply producer nor a coherent shared mailbox
has passed its ownership/lifetime gate. See
`PHASE6-SHARC-AUDIO-SNAPSHOT-ABI.md`. This is client progress, not the required
known-state hardware observation and not Phase 6 completion.

The tempting PM `0x910e0` 1–12 selector has also been audited and rejected as
the protocol dispatcher: all seven direct callers belong to fixed floating-
point model initialization. The retained negative result prevents selector 8
from being conflated with the independently proven LPC scalar-property opcode.

Priority-control checkpoint (2026-08-31): the completed SHARC-frame publication
proof and fixed Root control manifest are now joined to the existing bounded
reader lifecycle. An offline firmware policy admits only MainOutL, MainOutR,
Ampout, Headphone and GuitEnable through selectors 0--4; the matching Rust type
rejects noncanonical or incomplete scalar results. Static C/Rust tests and
strict Clippy pass. The policy remains disabled because successful fresh Root
generation reconstruction and synchronized reauthorization are not yet proven;
therefore no live property request or device mutation is authorized by this
checkpoint.

Completion note (2026-09-01): the priority-control transaction remains disabled
until Phase 7 differential work supplies its live ownership evidence. That does
not keep Phase 6 open under the accepted volatile-agent architecture: the fixed
catalog, effect shadows, audio rings, I2S and DSP transmit metadata are now
available through a replaceable read-only agent, which is the stated minimum
needed to begin that differential discovery safely.

## 7. Perform differential discovery

For each physical/software action: capture a baseline, change exactly one
condition, capture again, diff, correlate with firmware call sites, and repeat.
Experiments cover connectors, controls, USB streams, amp/effect bypass, output
routes, every observed sample rate, and Bluetooth operations.

Run these as replaceable volatile-agent modules. Order the work by user value:
output identity/routing and levels; guitar mute and clean/bypass state; tone and
preset state; codec/sample-rate topology; then Bluetooth internals. Keep one
condition per capture and unload experimental modules between unrelated tests.

Gate: publish an evidence-backed hardware capability map separating observed
facts, static inferences, hypotheses, and hardware limitations.

Completion note (2026-09-01): the gate is complete. Live USB/audio topology,
A/B/C/D preset differentials, effect shadows, the first rollback-safe boolean
write, analog/digital hardware inventory, and Bluetooth SPP/robust transport
are classified in `PHASE7-CAPABILITY-MAP.md`. The map explicitly preserves
unproved output independence, clean response, extra sample rates and the open
Bluetooth router/editor acceptance condition as limitations rather than
features.

## 8. Add narrowly bounded volatile writes

- Require a challenge/unlock plus explicit host confirmation.
- Allow only individually documented RAM/register fields.
- Permanently block flash, boot configuration, and arbitrary addresses.
- Journal original values, verify every write, expire changes automatically,
  and restore on timeout/reset where hardware permits.
- Put write implementations in the volatile agent. The permanent loader only
  transports authenticated, hash-pinned agent images and cannot directly issue
  hardware-control writes.

Gate: prove timeout rollback and recovery for each write class before using it
for routing, gain, mute, bypass, clock, or DMA experiments.

Boolean service-property checkpoint (2026-09-01): the first fixed volatile
write class passed live. A generation-bound one-use challenge runs only a
64-tick FX1 inversion through the stock front-panel store/call sequence and
restores the journaled byte before replying. Both stock calls returned
non-error status 4, set/restored shadows were 1/0, the agent stopped, and
before/after ADS2 records differed only in running DSP cursors. This authorizes
reuse of the pattern for separately gated boolean properties; it does not
authorize other write classes. See `PHASE8-BOUNDED-FX1-WRITE.md`.

Completion note (2026-09-07): the remaining No-Amp model class passed live.
The generation-bound worker used the stock constructor and start-task API,
journaled model 77, applied No Amp model 66, then autonomously restored 77
before reporting completion. All stock calls returned zero, its task reached
terminated flags `0x5`, loader teardown was clean, and stock USB/audio remained
healthy. Together with the previously proven Root and ten GuitarProc boolean
transactions, this completes the Phase 8 gate for the controls needed by the
clean-guitar experiment. Other future write classes still require their own
rollback proof before use.

## 9. Implement and measure the clean-guitar MVP

- Route the Hi-Z ADC to USB without amp, cab, effects, EQ, dynamics, or ambience.
- Establish defined gain/headroom and low-latency monitoring.
- Route to every proven independent physical output bus.
- Integrate with JACK/PipeWire and `external-effects-host`.
- Measure frequency response, noise, THD+N or a documented substitute,
  headroom, latency, crosstalk, channel mapping, and processed-versus-bypass
  behavior.

Gate: measurements demonstrate the clean path; listening or preset names alone
do not count.

2026-09-07 control-state milestone: the 1,564-byte Phase 9 worker completed a
live fixed transaction in scheduler slot 15. It journaled property mask
`0x2ed` and model 77, selected No Amp 66, verified all ten GuitarProc booleans
disabled (`0x3ff`), held the state, restored all ten (`0x3ff`) and restored
model 77 with every task/model/error status zero. Loader teardown, stock 2.61
and 48-kHz stereo-duplex USB audio were healthy. This satisfies the bounded
control/rollback prerequisite only; the Phase 9 gate remains open pending a
synchronized guitar capture and objective response/noise/distortion/latency
measurements.

The follow-up reusable-worker build fixes task-slot exhaustion discovered after
the one-shot tests consumed slots 13--15. It retains one task across repeated
measurement sessions and adds explicit retire/task-exit confirmation before
loader STOP. The 1,856-byte deterministic artifact has SHA-256
`f9a7f872...d49ab`; two-session ARM emulation, seven focused Phase 9 tests,
77 Rust tests and strict Clippy pass. Its synchronized PipeWire capture harness
is documented in `PHASE9-SYNCHRONIZED-CAPTURE.md`. Live validation awaits one
normal reboot to reset the already exhausted stock task table.

2026-09-07 live measurement infrastructure: after the normal reboot, the
persistent worker passed in slots 13--15 while calibrating the stock sleep
argument. The final 1,860-byte SHA-pinned build uses 10,000,000 units and
produced a 10.0028-second CLEAN_ACTIVE capture in slot 15. All ten properties
and No Amp were verified, exact rollback completed with zero statuses, and the
576,000-frame stereo/48-kHz/S32 WAV was hashed. Its uncontrolled input measured
about -97.8 dBFS RMS on both channels; this is not a calibrated noise-floor or
response claim. The `amplifi-tt-clean` external effects host profile then ran live at
48 kHz/128 frames with `capture_FL -> external-effects-host -> playback_FL+FR`, zero
external effects host xruns, and clean exit. Calibrated stimulus, headroom/distortion,
processed differential, physical-output and round-trip latency measurements
remain before the Phase 9 gate can close.

2026-09-07 live-guitar milestone: a user-timed performance was captured across
the verified clean interval without reloading or consuming another task slot.
The 9.9876-second analysis window measured -25.41/-25.42 dBFS RMS and
-4.56 dBFS peak on capture channels 0/1, with interchannel correlation 0.9991;
the earlier uncontrolled window was roughly -97.8 dBFS RMS. The worker again
restored model 77 and mask `0x3ff` with terminal phase 6. This proves strong
live guitar passes through the USB-controlled clean workflow and both exposed
capture channels. Because the musical stimulus was uncalibrated, it does not
close the response, THD+N, noise-floor, headroom, latency, or physical-output
parts of the Phase 9 gate.

The calibrated runner now starts a deterministic nine-second stimulus only
after observing CLEAN_ACTIVE and records its exact hash, reference interface target, timing,
format and process outcome beside the TT capture. The one-second shorter
sequence prevents playback startup jitter from extending beyond the measured
ten-second firmware hold. The generated S32/48-kHz candidate is SHA-256
`68240f07...23ff`; its identity fixture has zero response error and numerical
THD+N below -174 dB. This completes the synchronized measurement tooling, not
the physical measurement gate.

2026-09-07 calibrated-input milestone: reference interface Output 4 was first looped to reference interface
Input 8, then the unchanged cable was moved to TT Guitar In. The synchronized
runner issued no TT EP0 requests during each stimulus. At unity playback the
clean TT capture peaked at -12.48 dBFS, measured -15.60 dBFS tone RMS,
-52.78 dB THD+N, and received 997 Hz at +8.82 ppm relative clock offset. Its
30-Hz--18-kHz response is 0.231 dB peak-to-peak before correction and 0.124 dB
after subtracting the measured reference interface/cable reference. Both USB capture channels
agree. The identical restored-stock capture peaked near -2.6 dBFS and differs
from clean response by about 50.5 dB peak-to-peak, objectively proving that the
bounded No-Amp/all-disabled transaction removes material stock coloration.
The first EP0-polling capture is retained as negative evidence: removing
control transfers during audio improved measured THD+N from -23.9 to the final
-52.8 dB. Remaining Phase 9 work is defined headroom, round-trip latency and
one-at-a-time physical-output routing/measurement.

The bounded maximum stimulus (0.25 peak at unity reference interface playback) then produced
-4.54 dBFS peak, -7.64 dBFS tone RMS, -57.85 dB THD+N and 0.228 dB response
span without clipping. It matches the peak previously reached by the user's
guitar performance and establishes at least 4.54 dB of clean digital headroom
at that reviewed strong-instrument level. Because Line 6 publishes no TT input
ceiling and no voltmeter was used, this is a tested lower bound, not a claim of
the analog clipping voltage. Input-side frequency response, distortion,
defined minimum headroom, channel mapping and processed differential are now
measured; physical-output and round-trip gates remain.

Main Out Left then passed a four-channel common-timeline test capturing the
reference interface stimulus monitor, TT USB L/R and the analog output through reference interface Input 8.
At 128 requested PipeWire frames it measured 24.77 ms guitar-to-USB, 32.98 ms
guitar-to-Main-Left and an 8.21 ms output leg. A complete 64-frame run improved
these to 22.81, 29.44 and 6.63 ms respectively, with 0.406 dB
Main-Left-versus-USB response span. Cross-device clock correction broadens the
tone in this four-channel graph, so its THD+N is not used; the separate
single-device captures remain authoritative for distortion. Main Right, Amp
Out, headphones, RCA and optical remain unmeasured.

Main Out Right passed the same 64-frame common-timeline run at 22.79 ms
guitar-to-USB, 29.58 ms total and 6.79 ms for the physical output leg, with
0.440 dB output-versus-USB response span. Direct L/R comparison measures only
0.084 dB tone-level difference, 0.173 dB response mismatch and seven frames
(0.146 ms) latency difference, establishing the quarter-inch Main outputs as a
matched stereo pair at the tested setting.

Amp Out passes bounded clean-state routing and rollback at 29.17 ms total and
5.98 ms beyond simultaneous USB capture, but is not a full-range clean output:
its response differs by 18.919 dB peak-to-peak, dominated by -18.08 dB at
30 Hz and -12.49 dB near 51 Hz, consistent with Line 6's documented
guitar-amplifier optimization. It is classified as a separate voiced bus.
Phase 10 must determine whether this voicing is firmware-selectable,
compensable, or fixed analog behavior; Phase 9 does not relabel it as clean.

The available headphone cable was stereo TRS-to-TRS.  reference interface Input 8 initially
revealed its own stale 50.0 dB sensitivity setting through a rejected capture;
the hardware-confirmed `reference-interface` CLI path reduced it to 0.0 dB and disabled its
compressor, improving idle from -19.3 to -65.94 dBFS RMS.  Left-only and
anti-phase playback still produced no correlated tip-minus-ring measurement,
confirming that a balanced TRS input is not a valid substitute for the required
dual-TS headphone breakout.  The user confirmed both headphone sides work but
directed the project onward.  Functional playback is therefore observed while
headphone pair measurement, RCA and optical remain open equipment gates; no
electrical headphone pass is inferred.

## 10. Expand the audio-interface firmware

USB-only application parity is an explicit Phase 10 deliverable.  The Linux
client must expose the complete tone editor and hardware preset librarian over
the TT's USB-B port: enumerate every bank entry; read names, UUIDs and
checksums; download and back up exact preset files; upload custom preset files;
move/reorder entries; activate a selected entry; and edit every proven tone
model/parameter operation supported by the mobile application.  Bluetooth is
reference evidence during reverse engineering, not a required user-facing
transport.  See `PHASE10-USB-EDITOR-LIBRARIAN.md` for the recovered protocol
and its independent read/write gates.

The next live-control implementation is frozen in
`PHASE10-CONTROL-MODULE.md`: one persistent RAM task composes the already
proven clean, guitar-enable, output and Master primitives with independent
journals and explicit restoration.  It must pass its complete offline gate
before the next reboot/load; this avoids consuming the reset task table with
one-feature experiments.

The offline gate is now complete for deterministic v4 SHA-256
`4f521577587f800048a97c96541dcf22300f27e73aa54bfdd69635434772faf1`.
The requirement-by-requirement state and the evidence still needed for broad
Phase 10 completion are maintained in `PHASE10-REQUIREMENTS-AUDIT.md`.

Current librarian checkpoint: loader v2 plus v16/v17/v18 provide exact live
access to all 100 native working-store objects, rollback-proven stock-writer
upload, arbitrary activation, and exact complete-bank move rollback. The host
has a full-bank-backup, atomically fsynced journaled keep-the-change command
and nonterminal-journal recovery. After a stop/reload EP0 timeout exposed a
known A+D lifecycle failure, new active-session pulse and commit commands were
built so one v18 task can verify, edit, activate, roll back, and commit without
repeated agent replacement. That path is now live-admitted: one uninterrupted
generation-1 v18 session passed activated ChannelVolume, known-donor,
absent-model and official `.l6p` pulses with exact readback and rollback while
remaining fault-free. The user then selected slot 99 for the first retained
transaction. A slot-99-specific `Clean: No Amp` candidate preserved that
slot's unproved metadata, committed through the still-active generation-1
worker, and read back byte-for-byte at SHA-256 `b12d6f92...f44241`; its journal
is terminal `committed`. A normal power cycle then returned stock 2.61 with an
idle, fault-free loader. Reloaded exact v18 reacquired slot 99 with the same
name, UUID, size, checksum and byte-exact SHA, completing the retained-write
reboot gate. Corrected app disassembly now also maps all six TT-native metadata
records, the group-to-slot table and all 23 GuitarProc tweak specials. The
packaged Linux workflow lists, selects and exports any of 100 slots and wraps
official-file or named-patch commits in fresh full-bank backup, validation,
journaling, activation and exact readback. Semantic v5 closes the complete
app-visible preset tag-2 surface with exact native labels; tag-5 remains an
explicitly internal, non-preset surface. Static stock disassembly now closes
the four output-named Root properties as GPIO-derived jack-presence mirrors;
they are excluded from the public routing API. Continue with an independent
SHARC/DSP route feasibility proof and the sample-rate clock gate, exposing
only behavior supported by firmware plus live evidence.

The first part of (3) and the corpus side of (4) are now offline-complete:
fixed-width native properties can be selected by property plus optional
object/model name, and the pinned current corpus yields 179 path/model bindings,
153 unique models and 506 property bindings. Full-catalog reconciliation now
accounts for all 351 firmware models, 835 property descriptors and 16 groups,
explicitly identifying 93 property-bearing models absent from the current
bank. Executable stock semantics authorize catalog-backed controls for 21
boolean and 762 scalar descriptors with normalized live-setter transforms.
Semantic v5 now labels and authorizes the complete app-visible preset tag-2
surface: forty SyncSelect descriptors and all three MixType descriptors. Four
non-editor tag-2 fields remain read-only, and five tag-5 fields remain excluded.
Broad model replay and mobile-app JSON serialization still required proof for
complete editor parity. Corrected app disassembly has now supplied the offline
serialization contract: the host rebuilds native tone state
from official L6Preset v5 JSON, matches the APK default against native slot 0
byte-for-byte, and validates conversions of all 59 bundled demo tones. Native
metadata is deliberately preserved and live replay still awaits the single-
worker rollback gate.

All 43 app-visible tag-2 bindings now have authoritative labels and bounds.
The supplied Android layouts map visible SyncSelect 0..14 to tempo-sync off
and whole-through-32nd note values; the TT image-5 tables map MixType 0..2 to
WetDry, ModWetDry and Wet. A live slot-99 value-2 pulse completed exact object,
metadata and selection rollback. Two rotary SyncSelect fields marked Hide and
the two non-preset 0/1 fields remain read-only; tag 5 is handled separately.

All five tag-5 descriptors are now classified as the internal
`GuitFixedEQ/AUDIOBLOCK_5_Band_EQ` filter-type surface: they never occur in
the 100 native presets and the recovered preset grammar does not serialize
tag 5. They are excluded from preset editing while retained as a separate
hardware-control research item.

Native tag-3 preset payloads are physical scalars, not uniformly normalized.
The editor JSON and semantic catalog now preserve that distinction; all 446
observed float bindings were checked against their named catalog descriptors,
with the single Gate Decay zero-vs-0.01 discrepancy recorded explicitly.

Named JSON editing now round-trips to exact native bytes for catalog-bounded
booleans and physical scalars via `librarian-apply-tone-patch`; enum writes,
type confusion and out-of-range values fail closed. Device replay remains a
separate live gate.

Named JSON writes now include all three GuitarFlow MixType values and all
forty visible SyncSelect 0..14 domains. Hidden/non-preset tag-2 fields remain
locked.

Model switching among known bank examples is now lossless and validated:
`librarian-transplant-model` copies a donor's complete selected-model/property
block rather than inventing defaults. This covers the 153 models represented
in the current bank corpus; construction for the remaining catalog models is
still open.

For absent models, a replay-locked zero-override candidate builder now follows
the stock model-first/property-count load grammar and enforces catalog group
membership plus exact saved-symbol resolution. It is not considered a proven
default constructor until a live pulse/readback/rollback gate passes.

Official `.l6p` import now covers the app's five accepted AMPLIFi-family device
IDs, all 14 native tone objects, the 23 GuitarProc routing properties, model
and parameter blocks, tempo, cab/mic translation, Air level, tempo-sync
special case and NoCabinet path. Exact catalog/map hashes and physical bounds
are mandatory. The proven bank-name record can optionally be imported; UUID
and other metadata remain template-preserved until the stock metadata mapping
and retained-write lifecycle are accepted live.

- Implement 96 kHz first, then 192 kHz, coherently across the confirmed
  CS4272/CS4392, SHARC, USB descriptors, endpoint/DMA rings, I2S and digital
  outputs. Do not spend implementation time on 32/64 kHz; the 44.1-kHz family
  lacks a proven board clock and is not a current target.
- Add feasible independent USB channels, routing/mixing, stereo pairing,
  monitor buses, loopback, mute/dim, and persistent settings.
- Repurpose Bluetooth for supported control, MIDI, transport, or audio roles.
- Implement practical Roland Capture-style workflows supported by TT hardware.

Gate: live acceptance covers each claimed feature, clean-path regression,
latency/stability, normal reboot, recovery boot, and stock rollback.

## Working rule

Execute this file from top to bottom. When a phase is blocked, continue only
with non-mutating static work that supports the next unmet gate; never treat
offline success as live hardware verification.

Architecture rule: permanent firmware contains only the smallest loader and
fail-safe lifecycle needed to host a volatile agent. Feature growth belongs in
replaceable RAM modules until a behavior is understood, measured and small
enough to justify a permanent hook. The large Phase 6 retained-lifecycle and
OUT-dispatcher build remains valuable regression evidence, but fitting it all
permanently is no longer a project gate.
