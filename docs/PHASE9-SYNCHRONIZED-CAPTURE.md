# Phase 9 synchronized clean capture

Status: reusable worker and synchronized idle/live-guitar captures validated;
calibrated converter and physical-output measurements remain.

The Phase 9 agent is now a persistent worker rather than a one-shot RTOS task.
Stock task exit sets allocated/terminated flags `0x5`; it does not return the
record to the 16-slot allocator. The earlier Phase 8/9 experiments therefore
used slots 13, 14 and 15 and a subsequent constructor correctly returned -1.
No audio/model/property write occurred in that failed timing probe.

After the next normal boot, one worker slot can service repeated armed clean
transactions. Each transaction independently journals the Amp model and ten
typed GuitarProc booleans, applies No Amp plus all-disabled state, holds, and
restores before publishing completion. A worker-retire command sets a shutdown
request only after a terminal rollback state. A separate task-status command
must observe the stock task's terminated flags before loader STOP can succeed;
STOP itself rejects while the worker can still execute from agent memory.

`tools/run_phase9_capture.py` starts (or explicitly reuses) the pinned worker
while `pw-record` captures the named AMPLIFi TT PipeWire source. It records
monotonic phase transitions, exact terminal state, WAV properties, stimulus
description and SHA-256 hashes in a non-overwriting JSON report. It requires a
successful `0x3ff` disable and restore mask, zero first error, and exact model
rollback. The report always leaves `clean_path_proven=false`; calibrated
stimulus, alignment and documented thresholds remain the measurement gate.

For converter measurements the runner accepts `--play-stimulus` only together
with an exact `--playback-target`. Playback begins after phase 4
(`CLEAN_ACTIVE`) is observed, and the report pins the stimulus hash, WAV
geometry, sink, start time, exit status and stderr. The generated sequence is
exactly nine seconds (one second silence, four-second 20-Hz--20-kHz logarithmic
sweep and four-second 997-Hz tone), leaving roughly one second of margin inside
the directly measured ten-second clean hold. Stimuli longer than nine seconds
are rejected before capture or device control begins.

The first analog run used PipeWire volume `0.1`. Roland specifies reference interface outputs
at 0 dBu nominal with 16 dB of
headroom. The stimulus itself peaks at -20 dBFS, so the enforced additional
-20 dB gain bounds the 997-Hz tone near -24 dBu / 49 mV RMS even if the output
reaches the documented +16 dBu full-scale ceiling. This is a conservative
guitar-level starting point. That live TT capture peaked at only -31.82 dBFS,
leaving more than 27 dB below the earlier successful guitar-performance peak.
The reviewed second-stage `0.5` run then peaked at -18.36 dBFS and measured
-44.94 dB THD+N. That observation authorizes the final `1.0` step: at most
about -4 dBu / 489 mV RMS for the tone at the reference interface's documented ceiling, with
an expected TT peak near -12.3 dBFS. Values above `1.0` remain rejected.

`tools/phase9_audio_measure.py` no longer assumes that PipeWire capture frame
zero equals stimulus frame zero. It accepts an explicit reference WAV,
cross-correlates every captured channel, selects the strongest valid channel,
records the offset in frames/milliseconds, and analyzes only the aligned
window. An identity fixture and a 1,234-frame lead-in fixture prove zero and
nonzero alignment respectively. This removes host startup latency from the
response calculation while reporting that latency as evidence; it does not
remove ADC/DAC clock drift or substitute for calibrated loopback.

THD+N uses the steady middle of the 997-Hz segment, fits sine, cosine and DC by
least squares, and reports residual RMS relative to fitted-fundamental RMS.
This avoids counting FFT-window leakage as distortion. The quantized digital
identity fixture measures below -150 dB and remains a calculation check, not a
claim about TT hardware.

## Physical measurement matrix

The available reference audio interface provides an independent stimulus DAC and reference
ADC. The safe measurement topology is reference interface line output -> passive attenuation
-> TT Guitar In, with every TT analog/digital output disconnected during input
measurements. This avoids an acoustic/electrical feedback loop through the TT.
Start at minimum reference interface output and increase only to the documented target level;
do not connect a speaker/headphone output directly to Hi-Z for calibration.

Required captures, all with exact cable/level descriptions in the report:

1. Hi-Z input shorted at the TT: silence-window noise floor.
2. reference interface output looped back to an reference interface line input through the same pad: reference
   converter/pad response and latency.
3. The unchanged reference interface output/pad connected to TT Guitar In during the verified
   clean interval: TT response, THD+N, headroom, latency and capture-channel
   mapping relative to step 2.
4. The same TT path with the original processed state: processed-versus-clean
   differential evidence.
5. Level-stepped 997-Hz captures below clipping to establish maximum clean
   input and defined gain, rather than inferring headroom from one level.
6. external effects host unity profile routed TT capture -> external effects host -> TT playback, with
   JACK graph, buffer size, xrun count and round-trip latency recorded.
7. Each claimed physical TT output connected one at a time to an reference interface input:
   Main L/R as a stereo pair, Amp Out, S/PDIF L/R as a pair, optical and
   headphones. Each run must identify whether USB playback, clean guitar, or
   both are present and measure channel leakage. Digital connections require a
   compatible reference interface digital input/clock configuration; absence of such hardware
   must be recorded rather than inferred.

No single guitar performance can establish frequency response or THD+N. It is
useful for audible regression and external effects host workflow acceptance after the
calibrated captures, but is not substituted for them.

## Calibrated input result

The user connected reference interface Output 4 to Input 8 for the reference, then moved the
unchanged cable end to TT Guitar In. The final runner deliberately performs no
EP0 status polls while the stimulus is active; an earlier polled run measured
-23.9 dB THD+N, while the zero-EP0 run measured -52.8 dB, proving that control
traffic is not measurement-neutral on this USB device.

At unity playback, the synchronized clean capture measured -12.48 dBFS peak,
-15.60 dBFS tone RMS, a received-tone offset of +8.82 ppm, and -52.78 dB
THD+N. The chirp-aware STFT estimator measures 0.231 dB peak-to-peak from
30 Hz--18 kHz; point-by-point subtraction of the reference interface/cable loopback reduces
that to 0.124 dB on both channels. The identical restored-stock capture peaked
near -2.6 dBFS and differs from clean magnitude by about 50.5 dB peak-to-peak.
This establishes a materially uncolored guitar-to-USB path and a strong
processed differential. It does not yet establish the clipping threshold,
round-trip latency, crosstalk between independent inputs, or physical outputs.

A separately hashed 0.25-peak stimulus was then run at unity playback, bounded
to the peak already demonstrated by the user's live guitar. The TT measured
-4.54 dBFS peak, -7.64 dBFS tone RMS, -57.85 dB THD+N and 0.228 dB response
span without clipping. This establishes a minimum 4.54 dB clean digital
headroom at the tested strong-instrument level. It intentionally does not
claim the undocumented absolute TT input-clipping voltage.

## Common-timeline Main Left result

`run_phase9_roundtrip.py` records four channels in one PipeWire stream: reference interface
Output 4's digital monitor, TT USB capture L/R, and the selected physical output
through reference interface Input 8. Main Left passed at both 128- and 64-frame requested
latency. The 64-frame run measured 22.81 ms guitar-to-USB, 29.44 ms
guitar-to-Main-Left and a 6.63 ms output leg; the corresponding 128-frame
figures were 24.77, 32.98 and 8.21 ms. The physical output differs from the
simultaneous USB response by 0.406 dB peak-to-peak at 64 frames.

Combining asynchronous reference interface and TT sources causes PipeWire clock correction
and broadens a steady tone, so THD+N from the four-channel graph is explicitly
not accepted. The common timeline remains authoritative for latency and
low-latency stability, while the separate synchronized capture is
authoritative for the -57.85 dB system THD+N result.

A synthetic four-channel fixture with exact offsets 100/200/202/300 frames
independently verifies the latency arithmetic: the analyzer returned 101 frames
for averaged USB input, 200 frames for physical round trip and 99 frames for
the output leg, with zero response differential.

Main Right then passed the same 64-frame run at 29.58 ms total and 6.79 ms for
the output leg. Relative to Main Left, its tone level differs by 0.084 dB,
response by 0.173 dB peak-to-peak, and latency by seven frames / 0.146 ms. The
quarter-inch Main outputs are therefore a measured stereo pair at this setting.

Amp Out passes signal, rollback and latency (29.17 ms total, 5.98 ms output
leg) but differs from simultaneous USB by 18.919 dB peak-to-peak. It is down
18.08 dB at 30 Hz, 12.49 dB near 51 Hz and 2.67 dB at 18 kHz. This is a
measured, separately voiced guitar-amp bus rather than a full-range clean
output, and becomes an explicit Phase 10 feasibility/control target.

Offline evidence:

- persistent candidate: 1,856 bytes, SHA-256
  `f9a7f872d3abad5747e697901e1b2fea31e0ed5f0475552b2cd404aad63d49ab`;
- eight focused Phase 9 tests pass, including two complete transactions through
  the same emulated worker before retirement;
- 77 Rust tests and strict Clippy pass;
- deterministic repeated ARM builds are byte-identical.

Live guitar evidence:

- `clean-session-live-guitar.wav` SHA-256
  `7d4d34c6a11c067aee15333cb040badcaf4a5d394b45a12c8cdcdfeeab951ee7`;
- verified clean interval: 479,403 frames / 9.9876 seconds;
- channel RMS: -25.41/-25.42 dBFS; peak: -4.56/-4.56 dBFS;
- interchannel correlation: 0.9991;
- the stimulus was a user-confirmed performance, not a calibrated test signal,
  so this is live workflow and channel evidence only.

Calibrated stimulus candidate:

- `evidence/acquisitions/phase9-20260907/calibrated-stimulus-9s.wav`;
- 432,000 stereo S32/48-kHz frames, SHA-256
  `68240f077c9b61e3eea41b82d360115929a74e4077cf8ee66c86e4e293be23ff`;
- digital identity analysis reports zero response error and numerical THD+N
  below -174 dB, which verifies the calculation path only;
- the exact playback command was exercised unlinked and intentionally stopped
  because an unlinked PipeWire stream has no clock. No physical output received
  that validation signal. Completion must be tested with an explicitly selected
  reference interface sink after the safe cabling topology is confirmed.

Live order after one normal reboot:

1. Verify stock version/audio and loader idle state.
2. Load the exact persistent candidate once.
3. The first reusable-worker run completed a 10,000-unit transaction in about
   104 ms including setup/restore and host polling. A synchronized follow-up
   measured the 1,000,000-unit CLEAN_ACTIVE interval as 1.008 seconds.
4. Live evidence therefore fixes the measurement hold at 10,000,000 units for
   approximately 10 seconds. Do not substitute the earlier static SysTick
   inference for this directly observed sleep-argument scaling.
5. Run synchronized silence and guitar captures, reusing the same worker.
6. Retire the worker, observe task termination, then STOP the loader.

No task record will be manually cleared or reused: stock supplies no delete
API, and direct scheduler-table mutation is outside this gate.
