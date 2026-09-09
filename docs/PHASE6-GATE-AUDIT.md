# Phase 6 gate audit

Reviewed 2026-08-30; evidence checkpoint added 2026-08-31. **Incomplete.** This covers all nine Phase 6 bullets in
`USB-DIAGNOSTIC-MONITOR-PLAN.md`; it does not replace or narrow that plan.
Each area needs bounded read policy, authoritative static decoding, and a
known-state live observation. A tested offline decoder alone does not pass.

## Current evidence and missing proof

| Required area | Evidence inspected | Remaining gate work |
| --- | --- | --- |
| CPU, interrupts, memory, RTOS tasks/queues/heaps | Pinned LPC/SHARC images, bounded firmware reads, SHARC interrupt helpers and nested saved-state sequences | Bounded live task/queue/heap and interrupt-state decoders; complete relevant ABI and bounds |
| Audio DMA and buffers | GPDMA command 0x24; completed all-dma-*-v2 captures; SSP1 DMA ownership | Identify USB PCM buffer ownership and DSP/audio DMA topology; SSP1 control transport is not proof of PCM routing |
| ADC/DAC, digital audio, codec control | I2S0 command 0x20 and USB-stream correlation | Identify audio converters, their control registers and bounded live state; LPC control ADCs are not guitar ADCs |
| PLLs, clocks, dividers, sample rate | Audio-clock command 0x21; I2S0 format/rate fields; fixed 48-kHz host captures | Complete codec/DSP clock tree and supported rate constraints; LPC snapshots alone do not establish end-to-end rate control |
| GPIO, muxes, relays, mutes, LEDs/buttons/knobs | Peripheral MMIO reference inventory | Named safe snapshots and physical control correlations; connector assignments are not proven by register references |
| USB descriptors, endpoints, streams | USB0 command 0x23, endpoint list 0x2000c800, playback/capture/duplex differential captures | Bounded endpoint/buffer ownership decoding; verify any additional channels rather than infer them from connector count |
| S/PDIF and optical transmit state | Pinned SHARC image directly accesses DIT transmitter control/status banks, DIR receiver control, SRCCTL0 and all four Precision Clock Generator groups | Resolve DAI/SRU physical routing, active clock/source values, connector independence and a live known-state observation |
| Bluetooth transport/messages/profiles/boundary | iWRAP MUX framing, stock command literals and USART0 writer; earlier A2DP observation; UART2 misattribution corrected by pinned execution/call paths | Bound receiver/event decoder, establish installed module/version and available roles; no profile writes authorized by this audit |
| DSP services/routes/mixers/effect state | Proxy framing, stock catalog properties and SHARC transport-marker decoder | Live bounded service/property reads and resolved state semantics; property names do not prove amp/cab/effect bypass |

Evidence pointers are in `PHASE6-HARDWARE-MAP.md`. Specific inspected artifacts
include `all-dma-idle-v2.txt`, `message-adapter-uart-addresses.txt`,
`serial-frame-users.txt`, and the regenerated `sharc-transport-markers.json`
under `evidence/derived/firmware/phase6/`. Existing playback/capture/duplex
results remain historical observations; they were not rerun in this audit.

## Fresh read-only observation

`reaudit-readonly-20260830.json` records six successful commands from a freshly
built locked release client, with its SHA-256. Device enumeration was
001:086, VID/PID 0e41:5064. The approved bridge status, I2S0, audio-clock,
USB0, GPDMA, and final bridge status were read sequentially.

- Bridge state/error remained 0/0 before and after.
- I2S0 DAO/DAI were 0x7fb, state 7: stopped at observation time.
- Clock fields matched the prior stopped-I2S observation.
- DMA channels 3/5 retained SSP1 DR 0x400c5008 as source/destination.
- Channel-page enabled masks differed (one page saw zero): the sequence is
  not atomic, as already documented; no global freeze is inferred.

No controlled stimulus was applied. These reads verify monitor availability
and register observations, not audible quality, absence of coloration,
long-term stability, or a new normal/recovery/rollback test.

## Priority and phase boundaries

Linux USB output control is now the first user priority, followed by guitar
mute/clean path and tone editing. The [Master setter execution audit](PHASE6-MASTER-OUTPUT-LEVEL.md)
establishes the normalized front-end input scale for tested finite values
and proves its local index changes before a potentially failing DSP write.
Do not use that shadow as applied-output readback. Bounded DSP property reads
and physical output correlation remain required; Bluetooth implementation
is deferred without removing it from the overall goal.

The [Root dispatch execution audit](PHASE6-ROOT-PROPERTY-DISPATCH.md) verifies
all eight output/mute/gain descriptor mappings through the actual lower-level
read/write wrappers using the captured table. The read wrapper changes the
type tag before a potentially failing proxy read; stale payload rejection
is therefore mandatory. No current applied values or live writes are proven.

The [raw reply-count audit](PHASE6-REPLY-RAW-COUNT-GATE.md) identifies a
missing integration check: stock's 32-bit count-to-byte conversion loses
information before the planned late reply hook. Original scalar count must
be validated before conversion; normalized status 4 is not sufficient.

2026-08-31 checkpoint: [UART attribution](PHASE6-UART-ATTRIBUTION.md)
resolves the historical USART0/USART2 contradiction without a device request.
UART2's physical peer remains unknown; Bluetooth's complete gate is not met.

[Receive-bound audit](PHASE6-IWRAP-RECEIVE-BOUNDS.md) consolidates the existing
slot/copy bounds and adds pinned execution showing that the stock event-prefix
helper ignores its supplied payload length. A bounded offline frame decoder
now checks lengths before event classification; live frame acquisition and
event-parameter interpretation remain open. Existing AHW1 captures do not
cover the receive slots and cannot substitute for this observation.

The newer `callback-boot102-20260831/report.json` under the Phase 6 evidence
directory records successful exact-image verification, bounded service and
callback snapshots, and 20-second simultaneous USB playback/capture with
healthy monitor checks and unchanged AHB code. This supersedes the absence
of any controlled duplex acceptance for the earlier installed candidate;
it does not prove audible fidelity, DSP property values, independent output
routing, or long-duration stability. Its `complete` field applies only to
that narrow acceptance run, not this phase.

Pause further experimental USB reader/lifecycle expansion unless a specific
required hardware read depends on it. Remaining work is judged against the
nine hardware areas above, not the number of transport regression tests.

The recent DSP decoder work supports transport understanding but does not
cover the converter, routing, or live effect-state gates. Prioritize the
bounded DSP service/property-read path and converter/output ownership now;
continue control-flow decoding where it is needed to make those reads safe.
Do not attempt arbitrary DSP requests based only on catalog names.

The [guitar-enable shadow audit](PHASE6-GUITAR-ENABLE-SHADOWS.md) identifies
five fixed effect-enable bytes and one Wah word. These are local state,
updated before the forwarding write completes, not acknowledged DSP state.
The stock getter still performs a synchronous remote read. The
[fixed snapshot candidate](PHASE6-EFFECT-SNAPSHOT-CANDIDATE.md) is implemented,
offline tested, deterministic, and installed with full USB readback; its
first normal reboot and bounded live execution validation passed in
`effect-shadows-v1/postboot-check-20260830.json`. Custom identity and all
fixed snapshot commands responded. The user subsequently confirmed PC,
Bluetooth and guitar audio work and sound good. Controlled stability and
clean-signal measurements remain pending.
It is not bypass proof.

The [polled SSP ownership investigation](PHASE6-SSP-POLLED-OWNER.md) traces
the currently mapped generic transfer callers to a record-based loader using
SSP1. Generic SSP0 references are not evidence of codec control. Converter
ownership remains unresolved; DSP initialization and board chip identification
remain the relevant next sources.

[Photo-based converter leads](PHASE6-CONVERTER-PHOTO-LEADS.md) record an
unconfirmed CS427x/CS4272 candidate at U8. Manufacturer documentation adds
conditional stand-alone-mode and SPI write-only constraints; the chip model,
wiring, supported TT rates, and outputs are not yet established.
The corrected SHARC scan rejects an earlier L3/L4-as-address decoding error
and now pins a genuine I4-based generic SPORT DMA parameter dispatcher for
SPORT0A/B, 1A/B, 2A, 3A and 4A/B. Active channels, SPCTL values and DAI/SRU
pin routing remain unproven.

The [SHARC S/PDIF ownership audit](PHASE6-SHARC-SPDIF-OWNERSHIP.md) adds
authoritative direct-DM references to both DIT channel-status banks, DIT user
bits/update, transmitter and receiver control, SRCCTL0 and all Precision Clock
Generator groups. This proves the DSP image contains the relevant digital
output and clock-control machinery. It does not identify the active TT route,
prove electrical/optical connector independence, or authorize a setter; DAI/SRU
decoding and bounded known-state readback remain required.

The [SHARC SRU route audit](PHASE6-SHARC-SRU-ROUTES.md) now resolves paired
constant code paths that connect PCG A clock/frame sync to SPORT0--4 and DAI
pin-buffer inputs 13/19, or force those same routes low. Corrected packed-code
coverage also proves `SPORT4_DB_O -> DIT_DAT_I`, DIT timing from PB13/PB19/PB14,
and an internal `DIT_O -> DAI_PB04_I` assignment. All PBEN fields are low at
the directly observed initializer boundary. The complete packed program has
54 direct PBEN accesses, none after index 381, and initialized main PM has
none; the initializer returns at 495 with all `SRU_PBEN0..3` fields known LOW.
This establishes the internal S/PDIF graph but not a driven physical pin.
Only synthesized indirect PBEN state and board-net pin correlation remain
unresolved.

The [PCG A configuration audit](PHASE6-SHARC-PCGA-CONFIG.md) pins an adjacent
constant sequence with clock divisor 8, frame-sync divisor 512, a 64-bit frame
and half-clock phase. This is a strong stereo serial-audio timing lead, not a
sample-rate proof: PCG input source/frequency and live register state remain
unresolved.

The [packed audio initializer audit](PHASE6-SHARC-PACKED-AUDIO-INIT.md) now
connects the previously isolated reset, PCG A, SRC0-I2S and active SRU routines
in one ordered L48 program stored inside `INIT_L32`; the separate
[audio reset audit](PHASE6-SHARC-AUDIO-RESET-PATH.md) pins its zero provenance.
The packed-program decoder now closes the prior static contradiction: logical
instructions 311..314 set `SRU_CLK4.PCG_EXTA_I` to selector 13,
`DAI_PB14_O`, before PCG A runs with divisors 8/512. The same initializer
clears all five `SRU_PBEN2` fields and its only later PBEN2 write touches PB13,
proving PB14 remains a physical input to the SHARC. The remaining gates are
the external pin's board component/frequency and live register state. The
known-bit analysis additionally recovers SRC0 input from PB11/PB12/PB15,
output timing from PB13/PB19, and shared PCG-A timing for SPORT0--4. Its
exhaustive direct-access inventory finds no `SRC0_DAT_OP` consumer, so SRC0
cannot yet be assumed to bridge host and converter rates. Direct main calls to
packed logical indexes 0, 38 and 534 now prove runtime PM placement and entry.
Immediately before the index-534 call, main code loads 12,288,000 and 48,000
(an exact 256:1 ratio). The minimum
confirming live page remains CTLA0/1, SYNC1 and SRU_CLK4; no active-clock
frequency is inferred from the expected 48-kHz result.

The [tuner transition audit](PHASE6-TUNER-GUITAR-ENABLE.md) maps the stock
sequence to Main.GuitEnable and Tuner.Enable, including uncompensated
second-write failures. This is a top-level enable/mute lead, not an amp/cab
bypass implementation or a passed Phase 8 write gate.

The [I2S buffer trace](PHASE6-I2S-AUDIO-BUFFERS.md) identifies the fixed
CPU-transfer state, transmit/receive scratch buffers, and a constructor
shared with USB endpoint setup. Static ring ownership now maps endpoint
0x03 OUT to playback and 0x83 IN to capture; fixed metadata command 0x27 and
its conservative host decoder pass offline tests. The reproducible
`audio-ring-metadata-v1` candidate is now installed with full USB readback;
[normal reboot and first live validation passed](PHASE6-RING-INSTALL.md).
Both metadata pages responded after exact active-image verification. A
user-authorized 30-second guitar USB capture completed with no observed ring
underrun/overflow increments; capture counters advanced while playback
remained idle. Controlled playback/duplex metadata observations and broader
stability/recovery remain unverified for this candidate.
SSP GPDMA is not a PCM-path proxy.

The new `effect-shadows-v1/postboot-host-audio.json` preserves cached raw USB
descriptor records and Linux ALSA stream state from USB 001:087 without
opening PCM or sending USB requests. Both streams were stopped; playback
interface 3 / endpoint 0x03 and capture interface 4 / endpoint 0x83 still
expose two channels, S32_LE containers, 24 significant bits, fixed 48000 Hz,
and 125-us data packet intervals. Playback uses capture as implicit feedback.
This agrees with the static ring direction and historical stock topology.
It proves host-visible enumeration, not physical sample alignment, clean
guitar routing, independent connector buses or working audible output.
At this advertised format, a 168-word ring holds 84 stereo frames, nominally
1.75 ms at 48 kHz; this is capacity arithmetic, not measured latency or
current occupancy. `tools/snapshot_tt_host_audio.py` captures this evidence;
two unit tests cover lossless descriptor records and malformed lengths.

Phase 7 remains incomplete across the required controls/connectors/rates.
The [stock bypass catalog lead](PHASE6-STOCK-BYPASS-MODEL.md) ties model 66
`Bypass` to `No Amp` metadata and cabinet names, including the unresolved
`volume` string `0.57`. This identifies a concrete model-selection target
for static tracing, not unity gain or a proven clean route.
Phase 8 still requires per-write rollback proof. Phase 9 has no accepted
clean-signal measurement in this audit, and Phase 10 feature feasibility and
live acceptance remain outstanding. Keep the full goal active.

The [USB/DSP task-context trace](PHASE6-USB-DSP-TASK-CONTEXT.md) now maps
the fixed 16-slot scheduler table, EP0 event task, and separate DSP reply
task. Startup CONTROL=2 is statically visible; the live hook's CONTROL
value remains unsampled. The trace supports an asynchronous handoff design
and rules out interpreting scheduler wrappers as timeout cancellation.
No task/mailbox write or new live memory decoder was installed. Task-state
live validation, bounded transport and storage placement remain open.

The [DSP transmit-bound audit](PHASE6-DSP-TRANSMIT-BOUND.md) proves the
stock writer's partial-enqueue/blocking behavior and resolves receive/TX
capacities to 128/512 bytes. The 408-byte Bypass request fits the TX ring
in principle, supporting a whole-frame nonblocking submission design.
Runtime free space, exclusive producer ownership and publication ordering
remain unproven; no stock timeout/vtable change or ring write was made.

The [task snapshot installation](PHASE6-TASK-SNAPSHOT-INSTALL.md) now has
verified postboot execution: exact physical image hash, all fixed pages,
CONTROL=2, EP0 task 4, DSP reply task 9 and a bounded 13-node task list.
This supplies one known-state live RTOS observation. It does not authorize
task creation or establish every RTOS/queue/heap decoder required by Phase 6.
