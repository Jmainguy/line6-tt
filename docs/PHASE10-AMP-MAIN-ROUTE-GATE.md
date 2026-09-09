# Phase 10 Amp/Main stock-route gate

The official stock contract is narrower than arbitrary output routing: with
Amp Out connected, processed guitar is sent to Amp Out while Main outputs carry
Bluetooth audio only. `Ampout` is the DSP-visible jack-presence mirror that
selects this behavior. The earlier headphone-only override did not observe the
two affected buses and therefore cannot reject this narrower USB control.

`tools/run_phase10_amp_main_route_gate.py` freezes one simultaneous topology:

- reference interface Output 4 -> TT Guitar In;
- TT Amp Out -> reference interface Input 7;
- TT quarter-inch Main Left -> reference interface Input 8.

It validates the exact v13 agent and nine-second calibrated stimulus, records
both outputs in one clock domain, captures the physical-true baseline, applies
only `Ampout=false`, captures that interval, restores the first original value,
captures the restored interval, retires the worker, and uses guarded STOP. It
requires `--confirm-cables`, refuses output-file overwrite, and produces a
hash-bound JSON report. Cleanup restores before retirement even on an audio
process failure; a failed restore deliberately prevents unsafe STOP.

## Live result

The 2026-09-08 v2 acquisition passed. Both reference interface inputs were fixed at 0 dB
sensitivity with compressor, phase and low-cut disabled. In the physical-true
and restored-true windows Amp Out measured -81.27 and -80.72 dBFS, while Main
Left measured -93.49 and -94.24 dBFS. During the USB `Ampout=false` interval,
Amp Out fell to -92.28 dBFS and Main Left rose to -54.35 dBFS. Main therefore
gained 39.14 dB relative to either true interval; Amp restoration matched its
baseline within 0.55 dB.

This establishes that the journaled Linux USB override selects the stock
Amp/Main guitar-routing branch and that exact restore returns it. It does not
yet establish arbitrary per-output routing or Bluetooth routing control.

Evidence is hash-bound in
`evidence/acquisitions/phase10-20260908-amp-main-route-v2/report.json`; the
capture SHA-256 is
`de9f923e1ea902aa7b02efd19fcbdfaca201a1e84b63d0a2b86fa9495f93fa65`.
