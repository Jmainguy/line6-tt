# Converter photo leads — identities confirmed 2026-09-09

2026-08-30. Original-resolution inspection of the user-supplied main-board
photo `/tmp/codex-clipboard-ab3628da-dee7-475b-b062-802e7639b7b8.jpg`,
SHA-256 `7c6a4af8843c48462ac31bd912b8d14295d3687841c30796a2c5e5e9d80ca8af`.
No hardware access or writes were performed.

The newer original-resolution photographs preserved under
`evidence/source/board-photos-20260909/` settle the markings: U8 is a Cirrus
Logic **CS4272-CZZ** stereo ADC/DAC, U9 is a Cirrus Logic **CS4392-KZZ** stereo
DAC, and U5 is a TXC oscillator marked **24.576 MHz**. The original cautious
candidate language is superseded; current hardware conclusions are maintained
in `PHASE10-BOARD-CLOCK-CONVERTER-INVENTORY.md`.

## CS4272 implications

The manufacturer's [CS4272 DS593F2 datasheet](https://statics.cirrus.com/pubs/proDatasheet/CS4272_F2.pdf)
describes a 28-pin stereo ADC/DAC with up-to-24-bit conversion and rates up
to 192 kHz. These are chip capabilities, not proven TT board/firmware rates.

Sections 5.2.4 and 6 establish two important investigation constraints:

- The device defaults to stand-alone mode; control-port enable is a separate
  configuration choice. Absence of obvious codec initialization writes could
  reflect pin configuration, not a missing firmware function.
- Control-port SPI registers are write-only. Do not design a passive SPI
  readback gate assuming they support reads. I2C is another mode, but board
  wiring and mode selection must be established first.
- Control-port mode offers internal ADC-to-DAC digital loopback. Even if
  usable here, that would not itself deliver dry guitar to USB or identify
  which output connectors are connected to the DAC.

The current evidence does not justify writing CPEN, LOOP, clock, format,
mute, or filter fields. Analog conditioning, converter filtering, DSP
routing, and USB transport still require separate mapping and measurements.

### Parser-aware candidate control-port audit

2026-09-08. `tools/sharc_cs4272_control_inventory.py` now performs a bounded,
loader-aware scan of exact stock image 4 SHA-256
`9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b`.
It checks initialized L32 words and recognized L48 instruction immediates for
complete packed three-byte register-7 transactions at the confirmed CS4272
SPI write address (`0x20`) and both possible I2C write addresses (`0x90` and
`0x92`). The checked data values cover CPEN, recommended CPEN+PDN entry, and
their LOOP-enabled forms. All twelve exact candidates are absent. A synthetic
L32 fixture proves that the scanner detects a transaction and reports its
loader address; a modified-image test proves the production path rejects an
unpinned input.

This supersedes the earlier raw byte/nibble search. Its negative result is
narrow: it does not cover transactions assembled or copied at runtime,
separate byte writes, indirect DMA buffers, bit-banging, or default boot-kernel
behavior. U8 identity is now independently established by its marking and its
control pins visibly have routed traces, but the bus endpoint remains open. The
machine-readable result is
`evidence/derived/firmware/phase10/sharc-cs4272-control-inventory-v1.json`.

2026-08-31 correction: image-4 immediates `0x0c00` at SHARC addresses
0xe04dd and 0xe0787 are loaded into UREG codes 0x33/0x34, which are **L3/L4
circular-buffer length registers**, not I3/I4 address registers. Subsequent
indexed memory operations therefore do not resolve to SPORT register 0xc00.
An earlier working note/tool incorrectly labelled them SPCTL/DIV references;
that tool and its generated claim were removed. A decoder regression test now
names R/I/M/L/B UREG classes and pins this distinction. SHARC SPORT/DAI
ownership remains unresolved.

### Corrected SPORT DMA evidence

The corrected UREG-aware scan does find real I4 address loads in image 4:

| SHARC instruction | Register-group base | ADI group |
| ---: | ---: | --- |
| 0x8cdca | 0xc40 | SPORT0A DMA parameters |
| 0x8cdcc | 0xc44 | SPORT0B DMA parameters |
| 0x8cde6 | 0xc48 | SPORT1A DMA parameters |
| 0x8cde9 | 0xc4c | SPORT1B DMA parameters |
| 0x8cdec | 0x440 | SPORT2A DMA parameters |
| 0x8cdef | 0x448 | SPORT3A DMA parameters |
| 0x8cdf2 | 0x840 | SPORT4A DMA parameters |
| 0x8cdf5 | 0x844 | SPORT4B DMA parameters |

Five direct delayed branches feed the selected I4 base into common instruction
0x8cdce, which reads `DM(I4,M5)` into R1. M5 is runtime-selected, so this is
a read of one of the selected group's DMA parameter words; it is not yet
assigned to internal index, modifier, count or chain pointer. The first 0xc40
load is in an indirect-jump delay-slot path and remains a lead rather than a
resolved direct branch to the common access.

This is valid evidence that the SHARC program contains a generic SPORT DMA
parameter inspector/dispatcher spanning SPORT0A/B, 1A/B, 2A, 3A and 4A/B.
It is NOT evidence those channels are all active, connected to distinct TT
outputs, or initialized by this function. A bounded scan found no Type16/17
I0..I7 immediate load of the SPCTL control bases 0x400, 0x800, 0xc00 or 0x4800
in initialized L48 blocks. That negative scope does not exclude computed
addresses, other instruction forms, uninitialized blocks or writes by the
bootloader.

`tools/sharc_sport_dma_references.py` and its tests pin the exact eight base
loads, common access, and five branches. With the UREG regression suite, 25
tests pass. Converter identity, SPORT control values and DAI/SRU routing remain
unresolved. No live access was made.

## Next evidence needed

Confirm U8's full part line from an existing clearer image if available;
otherwise request a close-up only at the next convenient physical opening,
not as a reason to interrupt the pending normal-boot validation. Then map
reset/control/serial-audio pins to actual firmware GPIO/SRU owners and
determine stand-alone versus control-port operation. No speculative probe
is authorized by a candidate datasheet match.
