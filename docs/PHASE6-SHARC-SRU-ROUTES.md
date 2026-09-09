# Phase 6 SHARC SRU route audit

Status: **main and packed constant routes proven; connector correlation and
effective indirect state incomplete.**

`tools/sharc_sru_references.py` decodes the direct DM accesses to the
ADSP-21489 Signal Routing Unit in pinned SHARC image 4. The field widths,
destinations and selector names come from ADSP-214xx Hardware Reference tables
A-75, A-77 and A-78. The decoder reports only constant read/modify/write
sequences whose register and field replacement are statically bounded.

## Recovered paired route states

The first code path makes these assignments:

- DAI pin-buffer input 1 from pin-buffer output 14;
- DAI pin-buffer input 13 from Precision Clock A;
- DAI pin-buffer input 19 from Precision Frame Sync A;
- SPORT0 through SPORT4 clock inputs from Precision Clock A;
- SPORT0 through SPORT4 frame-sync inputs from Precision Frame Sync A.

The paired path routes the same three pin-buffer inputs and all ten SPORT
clock/frame-sync inputs to logic low. This is static evidence for a deliberate
shared audio-clock-domain enable/disable boundary spanning SPORT0--4. It does
not establish which path is currently executing.

That main-PM-only inventory was incomplete because it did not decode the
1,810-instruction program packed into `INIT_L32`. The corrected packed audit
proves `SPORT4_DB_O -> DIT_DAT_I`, with PB13/PB19/PB14 supplying DIT clock,
frame sync and high-frequency clock. The large initializer also assigns
`DIT_O -> DAI_PB04_I`, but simultaneously selects LOW for every PBEN field.
An exhaustive direct-address inventory over all 1,810 packed instructions and
initialized main PM finds 54 packed PBEN accesses, none after packed index 381,
and zero main-PM PBEN accesses. The directly called initializer returns at
index 495 with every field of `SRU_PBEN0..3` known LOW. Therefore the internal
S/PDIF graph is proven. Subsequent live PBEN readback established PB4 as an
enabled physical SHARC output, closing the synthesized-PBEN ambiguity. The
official manual identifies Optical Out as the TT's sole 48-kHz S/PDIF
connector; the RCA pair is analog Main L/R and there is no coax S/PDIF output.
The remaining boundary is PB4-to-optical-transmitter board-net correlation and
physical optical capture.

The packed audit also recovers SRC0 input from DAI PB11/PB12/PB15 and output
timing from PB13/PB19. An exhaustive direct SRU-data-register inventory finds
no consumer of `SRC0_DAT_OP` in main PM or the packed program. This blocks use
of SRC0 as an assumed transparent alternate-rate bridge until an indirect
route is found or live state proves one.

## Remaining physical-output gate

- Correlate DAI pins 1, 13, 14 and 19 to board nets or converter pins.
- Recover an indirect/synthesized SRU data assignment for `SRC0_DAT_OP`, and
  test specifically for synthesized PBEN addresses rather than another direct
  table scan.
- Resolve active SPORT control/DMA values and their audio buffer owners.
- Obtain a bounded known-state readback before designing any setter.

No device access, state change, firmware write or reboot was used.

## Reproduce

```sh
/home/jmainguy/.cache/line6-tt-re-env/bin/python tools/sharc_sru_references.py
/home/jmainguy/.cache/line6-tt-re-env/bin/python -m pytest \
  tests/test_sharc_sru_references.py -q -p no:cacheprovider
```
