# Phase 9 physical-output acceptance

Status: Main L/R pass; Amp Out routed/voiced; headphone playback is
user-confirmed but electrical pair acceptance, RCA L/R and optical remain.

These thresholds were frozen before measuring the remaining outputs. They
apply to the deterministic `68240f07...23ff` stimulus, 64-frame PipeWire
request, synchronized No-Amp/all-disabled interval, reference interface Input 8 at minimum
gain, and the four-channel common timeline documented in
`PHASE9-SYNCHRONIZED-CAPTURE.md`.

`tools/phase9_output_acceptance.py` applies these thresholds to the chained
session/measurement hashes and exits nonzero on any failure. Both Main outputs
pass the machine-readable checker; no row is promoted from pending by prose
alone.

## Per-output requirements

1. The 576,000-frame capture and nine-second playback complete without process
   error; the clean worker reaches phase 6 with model and all ten properties
   restored and `first_error=0`.
2. The physical capture peak remains below -1 dBFS. A missing/near-silent
   signal or clipped capture fails rather than being interpreted as routing.
3. Guitar-input-to-physical-output latency is no more than 40 ms at the
   requested 64-frame graph setting.
4. For full-range analog outputs, physical-output magnitude differs from the
   simultaneous TT USB capture by no more than 1.0 dB peak-to-peak from
   30 Hz--18 kHz.
5. A claimed stereo pair differs by no more than 0.5 dB in 997-Hz RMS level,
   0.5 dB peak-to-peak in response, and 1.0 ms in latency.
6. THD+N from the asynchronous four-channel graph is diagnostic only because
   PipeWire clock correction broadens its tone. E142's separate synchronized
   capture remains the distortion authority.

Amp Out is evaluated for signal, rollback and latency. If its documented
guitar-amplifier optimization produces more than 1 dB of response shaping, it
is classified as a distinct voiced bus rather than silently accepted as a
full-range clean output.

That classification occurred live: Amp Out is down 18.08 dB at 30 Hz and
12.49 dB near 51 Hz relative to simultaneous USB, is approximately flat in the
mids, and is down 2.67 dB at 18 kHz. It passes signal/rollback and 29.17 ms
latency but fails the full-range criterion. Phase 10 must determine whether the
voicing is firmware-selectable, compensable, or fixed in the analog path.

## Current matrix

| Output | Signal/rollback | Total latency | Response vs USB | Pair match | Result |
|---|---:|---:|---:|---:|---|
| Main Left | pass | 29.44 ms | 0.406 dB | with Right | pass |
| Main Right | pass | 29.58 ms | 0.440 dB | 0.084 dB level, 0.173 dB response, 0.146 ms | pass |
| Amp Out | pass | 29.17 ms | 18.919 dB, voiced | n/a | routed; not full-range |
| Headphones L/R | user-confirmed audible | pending | TRS-balanced attempts rejected | pending | needs breakout |
| RCA Main L/R | pending | pending | pending | pending | pending |
| Optical S/PDIF (48 kHz) | pending | pending | pending | stereo | pending receiver |

The official Line 6 Pilot's Guide confirms that the RCA pair is analog Main
L/R and that only Optical Out carries 48-kHz S/PDIF. The TT optical output
cannot plug into either Roland coaxial digital input directly. A
TOSLINK-to-coaxial S/PDIF receiver/converter is required for that physical
measurement; absence of one is recorded as missing equipment, not as an
inferred pass or unsupported feature.

## Required cabling

- Quarter-inch Main L/R and Amp Out: one ordinary TS cable per measurement is
  sufficient. A TRS cable is also acceptable for the balanced Main outputs.
- Headphones: use a stereo TRS male to two mono TS male breakout and measure
  Left and Right separately. Do not connect a stereo headphone TRS directly to
  one balanced Roland TRS input: that input measures tip-minus-ring, so equal
  L/R program can cancel and create a false routing failure.
- RCA Main L/R: use one RCA-male to quarter-inch TS cable or adapter per side.
- Optical: use a powered TOSLINK-input to coaxial-S/PDIF-output converter into
  a Roland coaxial input. An analog optical-audio DAC is not equivalent because
  it prevents direct digital format/rate/channel validation.

Keep reference interface Output 4 -> TT Guitar Input unchanged throughout analog-output runs.
Only the measurement cable feeding reference interface Input 8 moves between TT outputs. Set
reference interface Input 8 gain to minimum and phantom power off for every run.

## Headphone TRS-only attempt

The available cable is stereo TRS-to-TRS, not the required stereo-to-dual-mono
breakout.  The first two captures were correctly rejected: reference interface Input 8 was
still at 50.0 dB sensitivity and recorded continuous hum/noise around
-19.3 dBFS RMS.  The native `reference-interface` CLI then set only Input 8 sensitivity to
0.0 dB and disabled its compressor with full hardware readback; phantom,
Hi-Z, phase and low-cut were already off.  Idle improved to -65.94 dBFS RMS
and -52.02 dBFS peak.

At that verified-flat measurement setting, left-only and anti-phase USB
stimuli produced no correlated differential signal above the balanced-input
noise floor.  A balanced TRS input observes headphone tip minus ring, so this
is an invalid topology for certifying the two headphone legs; it is retained
as negative evidence and is not called a routing failure.  The user directly
confirmed that both headphone sides work and asked to move on.  This proves
ordinary function only, not level/response/latency pair matching.  A dual-TS
breakout remains required to close the electrical acceptance row.
