# Phase 10 LPC 96-kHz USB buffer sentinel

The first write gate used only the two minimum 96-kHz candidate pools:
`0x2000d480..0x2000d620` and `0x2000d880..0x2000da20`. Before the pulse, the
host durably recorded all 832 original bytes and their hashes. The fixed-address
RAM agent then backed up both pools internally, wrote an address-derived
sentinel, checked it for 4,096 rounds while stock stereo playback and capture
were active, restored every original byte, and verified the restoration before
replying.

The result was zero sentinel mismatches and zero restoration mismatches. Host
readback after the pulse exactly matched both durable pre-pulse hashes. The
agent stopped cleanly at loader generation 4/fault zero, and the stock 48-kHz
stereo USB topology remained healthy without a device reboot.

This completes the SRAM-placement safety gate for the minimum 96-kHz pools. It
does not make a partial rate patch safe: USB descriptors/controller geometry,
SHARC SPORT/DMA cadence, converter mode and device rate reporting must still be
changed as one coherent, rollback-capable transition. It does not authorize the
larger 192-kHz pools.
