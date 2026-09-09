# Phase 10 SHARC clock-family inventory

`tools/sharc_clock_family_inventory.py` exhaustively decodes every immediate
in every initialized L48 program block and every initialized L32 data word in
the exact stock image 4. It checks the common sample-rate and master-clock
families rather than searching packed bytes, which would miss SHARC instruction
encoding.

Only these exact constants exist:

- `12,288,000` at PM `0x8cc3a`, immediately before the known PCG-B quotient
  constructor.
- `48,000` at PM `0x8cc3b` in that constructor and PM `0x8f518` in the
  operation-`0x20` rate-query reply.

There is no exact initialized immediate/data word for 44,100, 88,200, 96,000,
176,400, 192,000, 11.2896 MHz, 22.5792 MHz, or 24.576 MHz. Image 4's decoded
SHA `9153c1fc...1a2b` is identical in every acquired official release from
2.00.00, 2.10.00, 2.50.02, through 2.61.00, so no released SHARC program adds
an alternate family.

This is authoritative negative evidence for an implemented stock alternate-
rate SHARC path, but it is not proof that U8 or the board clock hardware cannot
support another rate. The live PCG-A route still consumes PB14 externally with
divisor 512; together with the live 48-kHz rate, that predicts a 24.576-MHz
PB14 source. The 2026-09-09 board photographs identify U5 as an oscillator
explicitly marked 24.576 MHz and U8/U9 as CS4272/CS4392. Both converter
datasheets admit that same clock at 256x for 96 kHz and 128x for 192 kHz. The
board therefore has a coherent 48/96/192-kHz clock family; the unimplemented
boundary is the coordinated firmware/control transition, not oscillator
capability.

The checked machine result is
`evidence/derived/firmware/phase10/sharc-clock-family-inventory-v1.json`.

## Complete decoded-corpus cross-check

2026-09-08. `tools/firmware_clock_constant_inventory.py` independently scans
every 32-bit-aligned word, in both byte orders, across exact decoded images
0--9. It pins each image by SHA-256 before scanning. The sole hit is the same
big-endian `12,288,000` container at image-4 file offset `0x48f0`. None of the
other nine images contains an aligned 44.1/48/88.2/96/176.4/192-kHz or
11.2896/12.288/22.5792/24.576-MHz word.

The apparent 24.576-MHz byte sequences in numeric model image 6 are all
unaligned joins across adjacent halfwords and are therefore not 32-bit
constants. This corpus cross-check complements rather than replaces the SHARC
instruction decoder above: packed L48 instructions are not generally aligned
containers, which is why that decoder sees the two 48,000 immediates while the
aligned scan does not. Neither report excludes a value assembled at runtime or
proves a hardware limitation.

The machine result is
`evidence/derived/firmware/phase10/firmware-clock-constant-inventory-v1.json`,
SHA-256 `31f49704bc5164ad42fcbf935e49a3baccd0be279439cdca2e45db7434da0ac9`.

## Corrected physical DSP identity and PB14 package lead

2026-09-09. Reinspection of the original board photograph corrects an early
transcription error: the fitted DSP is visibly marked **ADSP-21489**, not
ADSP-21469. Analog Devices' ADSP-21483/6/7/8/9 Rev. I datasheet assigns
`DAI_P14` to lead 95 in the fitted 176-lead LQFP package. The shared
ADSP-214xx hardware reference used for the SRU/PCG register decoding remains
the correct architectural authority, so the recovered PB14 input route and
PCG divisors do not change. Package-specific physical tracing must start at
lead 95, however; any board-net conclusion based on an ADSP-21469 package is
withdrawn.

The same official device documentation confirms that the 21489 contains the
eight-channel asynchronous sample-rate converter and TDM-capable SPORTs. That
proves DSP-block capability only. Stock firmware configures SRC0 for I2S and
the active PCG-A path still consumes the external PB14 clock. The newly
identified 24.576-MHz source and converters establish 96/192-kHz hardware
ratios, but do not establish the separate 11.2896/22.5792-MHz family required
for 44.1/88.2/176.4 kHz.
