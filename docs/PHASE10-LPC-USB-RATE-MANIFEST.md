# Phase 10 LPC USB alternate-rate manifest

The exact current TT 2.61 LPC payload fixes the stock asynchronous audio path
at 40/48/56-byte packet choices, a 56-byte endpoint/DMA stride, four buffers
per direction, and 168-word rings per direction. The verifier pins the current
instruction bytes by file offset, avoiding the stale runtime labels in early
Phase 6 exports.

Only stereo 96 and 192 kHz are targets. The mandatory geometry preserves the
stock scheduler's one-sample-frame packet headroom and four buffers per
direction. Ring duration can either shrink with the higher rate or be preserved
by allocating larger rings:

| Mode | Packet choices | Endpoint/stride | Minimum ring | Minimum extra SRAM | Extra SRAM preserving 1.75 ms |
|---:|---:|---:|---:|---:|---:|
| 48 kHz rollback | 40/48/56 | 56 | 168 words / 1.75 ms | 0 | 0 |
| 96 kHz first | 88/96/104 | 104 | 168 words / 0.875 ms | 384 bytes | 1,728 bytes |
| 192 kHz second | 184/192/200 | 200 | 168 words / 0.4375 ms | 1,152 bytes | 5,184 bytes |

The minimum extra-SRAM figures include only the two enlarged four-buffer USB
pools. The duration-preserving figures additionally enlarge both rings. The
first 96-kHz experiment will retain the existing rings and must prove that its
seven-microframe depth and doubled callback cadence are stable before deciding
whether larger rings are necessary.

The deterministic report is
`evidence/derived/firmware/phase10/lpc-usb-rate-manifest-v1.json`. A partial
descriptor, packet, or buffer patch remains prohibited.

The minimum 96-kHz pools at `0x2000d480..0x2000d620` and
`0x2000d880..0x2000da20` have since passed static fit, repeated live reads, a
concurrent-duplex sentinel, and exact restoration. The complete LPC descriptor,
controller, endpoint and pointer rewrite is also pinned separately. Remaining
work is the coherent SHARC/converter/rate-query transition and doubled-cadence
service proof, not LPC placement discovery.
