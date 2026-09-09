# Phase 10 96-kHz cadence contract

Status: the static cadence topology is resolved; doubled-rate runtime capacity
remains a mandatory live gate.

The LPC I2S0 peripheral is a 2x32-bit slave. Repeated live snapshots during
stock playback, capture, and duplex show `DMA1=0`, `DMA2=0`, and `IRQ=0x401`.
The audio link is therefore FIFO-interrupt serviced rather than driven by an
I2S GPDMA transfer count. There is no LPC I2S divisor or GPDMA count to double.
The already pinned USB rewrite doubles the nominal per-microframe byte count
and expands every endpoint buffer and ceiling to the asynchronous 104-byte
maximum.

On the SHARC, SPORT0--4 retain 2x32-bit framing and receive their timing from
shared PCG-A. SPORT DMA requests are paced by serial transfers. Moving PCG-A
from 48 to 96 kHz makes unchanged sample-count chains finish in half the wall
time; neither framing nor a rate divisor belongs in those chains.

This closes the missing-static-edit question. It cannot establish processor
headroom: both interrupt/service paths run twice as often. Acceptance still
requires sustained simultaneous 96-kHz playback and capture, explicit
endpoint/ring/I2S/SHARC underrun and overflow observations, then an exact
48-kHz rollback.

Machine evidence:
`evidence/derived/firmware/phase10/96khz-cadence-contract-v1.json`.
