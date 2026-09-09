# Phase 10 SHARC 96-kHz manifest

The resolved SHARC rate transition has two static changes. PCG-A receives the
already rederived 96-kHz divisor/pulse-width words, and application operation
`0x20` query 3 changes its same-size `I12` literal load from 48,000 to 96,000.

SPORT0--4 retain the same two 32-bit slots and 64 serial clocks per frame. Their
clock and frame-sync inputs come from shared PCG-A through the SRU, so doubling
PCG cadence changes the sample rate without changing SPORT word length or slot
format. SPORT DMA requests are paced by serial transfers, so unchanged sample
counts finish in half the wall time. Repeated LPC snapshots separately prove
that I2S0 uses FIFO interrupts (`DMA1=DMA2=0`), eliminating a hidden LPC GPDMA
count rewrite. This resolves the static cadence question; it does not prove the
existing SHARC DMA callbacks and LPC interrupt service can sustain twice the
event rate.

The remaining hardware dependency is converter control. Both fitted Cirrus
parts support the clock ratio, but their double-speed transition must be
resolved and sequenced with PCG and USB quiescence before a candidate is safe.
