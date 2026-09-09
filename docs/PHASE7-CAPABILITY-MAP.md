# Phase 7 capability map

Status: **published 2026-09-01; observed capabilities and unresolved limits are
kept distinct.**

This map is the Phase 7 differential-discovery gate. It authorizes only the
specific next-phase write classes whose ownership and rollback are separately
proved; it does not turn an inferred property name into a hardware claim.

| Area | Directly observed | Static inference | Unresolved / limitation |
| --- | --- | --- | --- |
| USB audio | Linux exposes stable stereo playback and stereo capture at 48 kHz, S32_LE with 24 valid bits; simultaneous playback/capture passed while the volatile agent ran. | Stock descriptors and clock setup implement this fixed topology. | No additional USB channels or rates are advertised by stock firmware. Any expansion requires coherent descriptor, clock, codec, DSP and DMA work. |
| Presets | Front-panel A/B/C/D map to logical values 0/1/2/3 in `0x100054d4`; repeated settled snapshots agree. | The stock preset loader owns the blocking apply sequence. | Calling that loader from USB request context is unsafe; Phase 8 needs an asynchronous journaled command. |
| Effects | FX1--FX4, PostComp and Wah shadows are readable. A fixed-duration FX1 inversion and restoration passed live. | Stock front-panel store/call sequences identify individually typed boolean setters. | A boolean setter proves neither clean audio nor arbitrary parameter safety. Each further class needs its own rollback gate. |
| Guitar mute | Guitar works in normal operation; tuner entry stores `Main.GuitEnable=0` and exit restores 1. | `GuitEnable` is a typed top-level guitar-path gate, property `0x25f`, wire 3, tag 2. | It is not a bypass control and its dedicated typed route has not yet passed a bounded live-write gate. |
| Clean path | Firmware contains No Amp/Bypass and enable state for amp, cab, gate, EQ, dynamics and effects. | A candidate clean configuration can disable all processors while keeping `GuitEnable=1`. | Signal coloration cannot be claimed until recorded loopback/frequency/noise/latency measurements pass in Phase 9. |
| Analog outputs | Headphone, amp out and main L/R work in normal use; Main L/R are a measured matched pair and Amp Out is a separately voiced bus. | Later stock disassembly proves Root `MainOutL/R`, `Ampout`, and `Headphone` are physical jack-presence mirrors sourced from GPIO, not output enables. | The mirror fields cannot supply independent routing or mute. Per-bus control needs a new DSP route and converter-path proof. |
| Output level | The physical master control changes output level. | Stock tables and setters expose master/output-gain state. | Independent connector gain has not been demonstrated. |
| Bluetooth audio | Phone A2DP playback and guitar operation coexist and sound normal by user observation. | The module exposes A2DP sink plus an SPP editor channel. | Stock Bluetooth audio is not evidence of arbitrary host routing or USB-independent DSP buses. |
| Bluetooth control | SDP channel 1, insecure RFCOMM, IAP tokens, robust CRC/framing, sequence/ack and credit behavior are proven live. | Native assembly proves the reliable-stream SYN layout and editor destination `0x03ef`. | Clean sessions acknowledge the outer SYN but have not returned a router/editor response. No Bluetooth property write is authorized. |
| Recovery | Normal reboot, recovery boot and stock rollback have passed; volatile agents erase on reset. | The permanent loader is confined to a fixed upload window and cannot perform arbitrary writes. | The architectural reset is not a reliable whole-device reset; physical restart remains the recovery fallback. |

## Phase boundary

Phase 7 is complete because the capability map is evidence-backed and labels
unknowns rather than promoting them to features. Phase 8 may proceed one typed,
self-restoring write class at a time. Phase 9 remains the first point at which
an uncolored guitar path can be claimed, and Phase 10 may claim only rates,
channels, Bluetooth roles and output independence that pass live acceptance.

Primary evidence is indexed in `EVIDENCE-LEDGER.md`; detailed preset and
Bluetooth transcripts are in `PHASE7-PRESET-DIFFERENTIAL.md` and
`PHASE7-BLUETOOTH-TRANSPORT.md`.
