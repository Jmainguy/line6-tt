# LPC I2S CPU-transfer buffers and USB audio setup

2026-08-30. Static exports from pinned MainCode in the existing mapped
Ghidra project; no device commands, FIFO reads, or writes performed.

## Recovered data movement

`0x1000f4d8` clears 0x4c bytes at fixed SRAM 0x100006f4 and stores an
opaque context and two callbacks in its first three words. It enables bits
0x400 and 1 in I2S IRQ register 0x400a201c. The sample-transfer routine
`0x1000f510` uses the same state block:

| State location | Statically established use |
| --- | --- |
| 0x100006f4 | Opaque callback context |
| 0x100006f8 | Transmit-fill callback pointer |
| 0x100006fc | Receive callback pointer |
| 0x10000700 | Receive scratch words, read from I2S RXFIFO |
| 0x10000720 | Transmit scratch words, written to I2S TXFIFO |

The two scratch regions occupy the remaining 64 bytes of the 76-byte state
block: eight words each. This describes allocated layout, not a proof of all
runtime count bounds. The routine takes its loop count from the low byte of
I2S STATE >> 8; if below 4 it disables interrupts and enters a breakpoint
loop. No explicit software upper-bound comparison is visible in this routine.
Do not invoke the routine directly or read the FIFOs from the monitor.

The instruction sequence is concrete:

1. Call transmit-fill with `(context, 0x10000720, count)`.
2. For each word, read 0x400a200c into receive scratch, then write the
   corresponding transmit scratch word to 0x400a2008.
3. Call receive callback with `(context, 0x10000700, count)`.

This is CPU-mediated FIFO movement, not a GPDMA descriptor traversal in the
inspected routine. It explains why the SSP control-transport DMA snapshots
alone do not describe the USB PCM path. Vector ownership and timing still
require confirmation; callback/RAM observations have not been captured live.

## USB audio setup connection

`0x1000c440` calls I2S initialization `0x1000f468` and installs callbacks
0x1000c1dd (Thumb transmit-fill) and 0x1000bfed (Thumb receive) through
`0x1000f4d8`. The same constructor sets endpoint fields to 0x83 and 3,
registers callbacks for both, and zeroes 0x80-byte regions at 0x2000d800 and
0x2000d400. This links I2S initialization and these endpoint/buffer fields
within one object; it does not yet prove the complete endpoint DMA format,
buffer ownership, or physical connector routing.

Transmit callback `0x1000c1dc` explicitly zero-fills `count*4` bytes when
context+0x5c bit 1 is clear. Otherwise it calls `0x1000c018`; an error result
of -1 dispatches `0x1000bb90`. Receive callback `0x1000bfec` conditionally
calls `0x1000be7e` based on the byte at context+0x3c. Those next-level ring
buffer routines remain to be traced. A zero-filled transmit buffer cannot
be interpreted as an analog mute or proof of clean guitar capture.

## Evidence and next work

### Ring producer/consumer follow-up

The two rings are initialized by `0x1000c3c8` with capacity 0xa8 (168)
32-bit words. `0x1000bb68` zeroes indices, cumulative counters, error counters,
and first-error positions while preserving capacity and storage pointer.

| Role, inferred from proven copy direction | Metadata (40 bytes) | Sample storage, half-open |
| --- | --- | --- |
| To I2S transmit | 0x20000810 | 0x20000bb8..0x20000e58 |
| From I2S receive | 0x20000f38 | 0x20000838..0x20000ad8 |

Both allocations are 672 bytes and do not overlap the other ring's metadata.
`0x1000c018` consumes ring words into the caller's buffer. `0x1000be7e`
produces ring words from the caller's buffer. Both invoke `0x1000be78`,
which forwards `word_count << 2` bytes to the existing copy routine
`0x100809e2`. There is no sample shifting, gain, or format conversion in
these wrappers. This does not establish how significant audio bits are
aligned inside the words or prove the DSP-side samples are unprocessed.

Recovered metadata offsets:

| Offset | Meaning in inspected producer/consumer |
| --- | --- |
| +0x00 | Wrapped consumer index, in words |
| +0x04 | Wrapped producer index, in words |
| +0x08 | Cumulative produced words |
| +0x0c | Cumulative consumed words |
| +0x10 | Capacity in words |
| +0x14 | Sample-storage pointer |
| +0x18 | Consumer underrun count |
| +0x1c | Producer overflow count |
| +0x20 | Consumed-word counter at first underrun |
| +0x24 | Produced-word counter at first overflow |

Consumer availability is unsigned produced-minus-consumed. If below the
requested count, it records underrun, copies available words, zero-fills the
rest of the destination, and returns -1. Producer free space is unsigned
consumed-plus-capacity-minus-produced. If insufficient, it records overflow,
copies only the available portion, and returns 1. Copies split at ring end,
and indices wrap when reaching capacity. These formulas assume valid ring
state; corrupt or incoherently sampled counters must not be accepted as
safe lengths or used to chase the storage pointer.

The USB-facing producer `0x1000befc` consumes completed descriptor records
from context+0x34, derives transferred byte count from descriptor fields,
and passes `bytes >> 2` to the playback ring producer. Its literal
0x1000bfe0 resolves to 0x20000810. The USB-facing consumer `0x1000c0b4`
uses the receive ring at 0x20000f38 (literal 0x1000c1d0) to fill descriptor
buffers. Both handlers iterate four descriptor slots. Their callback event
numbers 2 and 3 are not themselves proof of USB endpoint direction; that
dispatch mapping remains to be checked separately.

### USB endpoint direction resolved

Follow-up inspection resolves that callback event mapping. Registration
`0x1001311c` uses `0x10013078` to compute
`slot = 2*(endpoint_address & 15) + ((endpoint_address & 0x80) != 0)`.
It stores the callback at controller-state+0x40+4*slot and its context at
controller-state+0x70+4*slot. The existing constructor registers endpoint
0x03 with callback 0x1000befd, and endpoint 0x83 with callback 0x1000c0b5.

| USB endpoint | Slot / callback offset | Completion event | Copy path |
| --- | --- | --- | --- |
| 0x03 OUT, host playback | 6 / +0x58 | 2 | USB descriptor buffer -> ring 0x20000810 -> I2S transmit |
| 0x83 IN, host capture | 7 / +0x5c | 3 | I2S receive -> ring 0x20000f38 -> USB descriptor buffer |

Dispatcher `0x10012028` invokes slot 6 with event 2 when its completion mask
contains 0x8; the raw sequence is at 0x10012200..0x10012216. For mask
0x80000, it invokes slot 7 with event 3 at 0x10012252..0x10012260.
This matches the event tests inside the producer/consumer handlers and
establishes direction independently of their names. Other dispatcher paths
deliver events 4/5; those are not handled as completions by these two audio
callbacks and are not assigned additional semantics here.

Evidence: `usb-endpoint-callback-register.txt`,
`usb-endpoint-register-callers.txt`, `usb-endpoint-dispatch.txt`,
`usb-endpoint-index-instructions.txt`, and
`usb-endpoint-dispatch-instructions.txt`. All are static read-only exports.
This resolves endpoint/ring direction but not the upstream DSP audio route,
sample significance within each 32-bit word, or independent output channels.

Relevant new exports: `i2s-ring-copy.txt`, `i2s-ring-copy-helper.txt`,
`i2s-ring-callback-literals.txt`, `i2s-ring-tx-literals.txt`,
`i2s-ring-producers-consumers.txt`, `usb-audio-ring-producer.txt`,
`usb-audio-ring-consumer-literals.txt`, and both
`i2s-ring-*-callback-instructions.txt` files in the Phase 6 evidence directory.
The latter instruction exports preserve incoming buffer/count registers
across the callback wrappers, clarifying the decompiler's omitted arguments.

A fixed metadata snapshot is implemented and offline tested in
`audio-ring-metadata-v1` (not installed). Vendor IN request 0x69, command
0x27, phase 1, index 0/1 and exact length 48 returns `RNG1`, a little-endian
page word, and ten metadata words. No pointer following or PCM reads occur.
The Rust `audio-rings` command preserves raw observations, labels them
non-atomic, and withholds occupancy unless capacity, fixed storage pointer,
index bounds, wrapping counter difference and index-distance checks agree.
Passing these checks is plausibility, not proof of a coherent snapshot.

All 48 Rust tests and strict Clippy pass, including full/empty rings,
index wrap, u32 counter wrap, invalid framing/pages and inconsistent metadata.
C host tests cover both pages, output guards and rejected request shapes.
Two offline builds produced identical manifests: payload 3216 bytes at
0x1001731c..0x10017fab, with 84 bytes of placement headroom. This headroom is
not a stack-usage claim. The bridge frame remains 80 bytes plus its wrapper.
TMF SHA256: `95e6cfa0bda56182c6594d2618f55d9fc2b413ee8eade44afdfd7b9f22427a52`.
Image0 SHA256: `d2825e662434142c5b0f91805bc116e4429766d55f345776bc68676b9de7b94f`.
Secondary payload and protected images 1..9 remain byte-identical.

Generated ARM disassembly checks request/direction/command at
0x10017574..0x1001759a, length/phase/page at 0x100175ca..0x100175d6,
selects the two fixed addresses at 0x100175e8..0x100175f4, and bounds the
word-copy loop to ten at 0x100175f8..0x10017606. It never follows word 5.
Candidate-local disassembly and section/symbol evidence are retained.
No live 0x27 request or installation has occurred.

All artifacts are under `evidence/derived/firmware/phase6/`:

- `i2s-stream-engine.txt`: state setup, I2S init, transfer routine.
- `i2s-stream-engine-callers.txt`: USB-facing constructor.
- `i2s-engine-instructions.txt`: exact callback arguments, FIFO accesses,
  and loop bounds.
- `i2s-engine-literals.txt`, `i2s-state-literals.txt`: fixed state and FIFO
  addresses; no physical register access used to generate them.
- `i2s-callback-literals.txt`: callback addresses and USB-facing SRAM fields.
- `i2s-audio-callbacks.txt`: initial callback decompilation.

The ring routines and constructor initialization are now traced above;
USB callback mapping and the offline metadata ABI are now resolved above;
live metadata validation remains pending. Do not sample PCM buffers
or invoke callbacks under the existing read policy. This finding advances
Phase 6 ownership mapping but does not pass the USB/audio buffer gate.
