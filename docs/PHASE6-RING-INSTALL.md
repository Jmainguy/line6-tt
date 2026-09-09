# Audio-ring metadata candidate USB installation

2026-08-30. Installed with verified full storage readback; **reboot pending**.
No new ring command was sent to the still-running effect-shadow firmware.

Precondition: effect-shadow build returned custom identity, passed the
postboot observation, and user confirmed PC/Bluetooth/guitar audio working.
Fresh bridge status was idle with zero error/counters. A new physical active
backup matched the exact accepted effect-shadow envelope SHA256:
`aed73ff1d1dac49b59e769a8e16603bfea6597dbf989db3b7f0559ffcc81cc92`.
Backup and validated extracted rollback are in `audio-ring-metadata-v1/`.
Rollback MainCode is 221748 bytes with SHA256
`b4b306469e7cebc94801db9159c71b1a0f2ec38b394fa1bc89468655ee526e2a`.

Release client rebuilt locked; SHA256
`e37d2cd12e3b9a60570cf998e4f340980872d975ad448bbf78cf5defa7ec2f97`.
Candidate decoded MainCode SHA matched its deterministic manifest:
`d2825e662434142c5b0f91805bc116e4429766d55f345776bc68676b9de7b94f`.

Tool-output transcription (all commands exited zero):

```text
bridge-backup audio-ring-metadata-v1/preinstall-active-envelope.bin
backup_bytes=222260 envelope_sha256=aed73ff1d1dac49b59e769a8e16603bfea6597dbf989db3b7f0559ffcc81cc92

--allow-recovery-state-change bridge-stage audio-ring-metadata-v1/image-00-decoded.bin --confirm-active-sha256 aed73ff1d1dac49b59e769a8e16603bfea6597dbf989db3b7f0559ffcc81cc92
staged_bytes=222364 staged_sha256=edb4097daeb5f90f88afee2adddf9262359fe52ed14bcc107ed783179d87d148
active_slot_changed=false

--allow-recovery-state-change bridge-commit --confirm-staged-sha256 edb4097daeb5f90f88afee2adddf9262359fe52ed14bcc107ed783179d87d148
commit=verified active_sha256=edb4097daeb5f90f88afee2adddf9262359fe52ed14bcc107ed783179d87d148

bridge-status
bridge_state=3 error=0 total_length=222364 next_packet=3475 payload_crc=0xa01b3c80
```

Commands used `target/release/line6-tt`; abbreviated artifact paths above
are under `evidence/derived/firmware/phase6/`. Stage compared every physical
readback byte; commit reread the complete active envelope and checked SHA.
This proves storage installation, not execution, PCM stability or bypass.

The new command adds only two fixed SRAM metadata reads, no PCM content,
DSP calls or audio routing changes. Payload is 3216 bytes, 84 bytes below
the placement ceiling. Offline C tests and 48 Rust tests passed earlier.
Exact ABI/static proof is in PHASE6-I2S-AUDIO-BUFFERS.md.

Next: one normal power cycle, no buttons held. Require idle bridge, verify
identity (shared with previous candidate, so not sufficient alone), confirm
active envelope hash, then read command 0x27 pages 0 and 1. Preserve raw,
non-atomic metadata and compare against known stopped/streaming conditions.
Do not use software reset. Normal/recovery/rollback and audio gates remain
scoped to the evidence actually recorded, never assumed from storage SHA.

## Normal reboot and first guitar capture

User reported reboot, then explicitly offered guitar playing for a bounded
recording. `guitar-capture-01/report.json` records the run at
2026-08-30 21:24:07..21:24:39 UTC. Idle bridge and custom identity passed;
full active-envelope backup matched the exact ring candidate SHA before
the first command 0x27. Both pages returned valid RNG1 frames and expected
capacity/pointers. Initial indices/counters/error fields were all zero.

The direct ALSA `hw:TT,0` capture completed exactly 1,440,000 stereo frames
at 48 kHz, S32_LE: 30 seconds, automatic sample limit, exit zero, no ALSA
overrun message. Recording stopped before post-capture observations.
Raw SHA256: `2255277a1e2368cf2e32daec6c6ff973b7ecc265063b04d1ebc6c34b01eafb7a`.
The raw file and a lossless PCM32 WAV wrapper are retained in that directory.

After capture, playback ring counters remained zero. Capture ring reported
consumer index 0x66, producer index 0x34, produced 0x2bf24c, consumed
0x2bf1d6, plausible occupancy 118 words. All four error/first-error fields
remained zero. Both observations are non-atomic and endpoint shutdown can
leave residual words. This live differential supports capture-ring ownership
and bounded metadata availability; it is not an exact accounting of the
userspace frame count. I2S was stopped before and after; bridge remained idle.

Both captured channels contain signal. Per-channel normalized RMS was
approximately 0.231 and 0.232, with 48/58 samples above 99% full scale;
peak magnitude was 2147483392. Possible saturation/headroom needs checking,
not a claim of clean gain. Many samples have nonzero low eight bits despite
the advertised 24 significant bits, so actual alignment/precision requires
further investigation. Only 103 of 1,440,000 stereo sample pairs were equal;
this does not by itself prove physical stereo-input independence.

This is one successful 30-second USB capture with zero observed ring error
counts. It does not establish long-duration stability, uncolored guitar,
per-output routing, or new recovery/rollback acceptance. User's earlier
PC/Bluetooth/guitar listening report applies to the previous effect build.

## Offline precision follow-up

`guitar-capture-01/precision.json` analyzes the same raw SHA without new
recording or playback. Every one of the 2,880,000 signed integer samples
is exactly representable in binary32, despite many having nonzero low eight
bits. This is consistent with a floating-point-precision output converted
to S32, rather than fixed 24-bit samples simply padded with eight zeros.
It does not identify the conversion stage or prove a specific DSP operation.
The earlier low-byte observation alone is not evidence of byte misalignment.

Both channels attain exact extrema +/-2147483392. Left counts at positive/
negative extrema are 19/17; right counts are 24/23. Repeated symmetric
near-full-scale extrema are a saturation/limiting lead, not localization
of clipping to the analog input, amp model, output gain or USB conversion.
No gain setting changed. The clean-guitar MVP still needs controlled
input-level and bypass measurements.

`tools/analyze_tt_pcm_precision.py` retains raw hashes, channel extrema,
RMS, near-full-scale counts and exact binary32 representability counts.
Three tests pass, distinguishing binary32 precision from fixed 24-bit
alignment, validating channel/extrema counts and rejecting partial frames.

## Existing playback observation — implicit-feedback constraint

At 21:27 UTC, preflight found playback already Running and ALSA capture
Stop. The proposed silence test was not started, avoiding interference with
the user's existing stream. `existing-playback-observation.json` records
three sequential snapshots through `tools/observe_tt_rings.py`; no PCM
device was opened and no sound was recorded or played by that script.

Both ring counters advanced in all three snapshots. Playback occupancy was
plausibly 108,116,112 words; capture occupancy 62,62,66 words. All observed
ring error fields remained zero. I2S DAO/DAI were 0x7e3 (running), compared
with 0x7fb before/after the earlier stopped capture. Bridge remained idle.
ALSA reported 48 kHz playback with endpoint 0x83 as implicit feedback while
capture remained Stop. These observations are consistent with the capture
endpoint being serviced for playback feedback without a userspace capture
stream; ring activity alone must not be labelled a user recording.

This was opportunistic observation, not a controlled one-variable playback
experiment. It verifies command availability during ongoing audio and
narrows stream-state interpretation, but does not prove causal isolation,
long-term stability, or the exact feedback implementation. In future clock/
endpoint changes, preserve this observed dependency until the driver and
firmware feedback path have been independently traced.

## Subsequent user reboot — read-only check

After the user reported another reboot, the TT enumerated as 0e41:5064,
bus 1 address 88. Build ID returned `jmainguy-2026083001`; bridge state and
error were both zero. Both ring pages answered with expected capacities
(168 words) and storage pointers, zero counters/errors, and plausible
occupancy zero. Architectural health returned CPUID=0x412fc231,
AIRCR=0xfa050000, SHCSR=0 and IPSR=0. These are postboot observations, not
new audio-quality measurements or a fresh exact-envelope hash validation.
No recording, playback, firmware write, reset or DSP transaction was issued.
