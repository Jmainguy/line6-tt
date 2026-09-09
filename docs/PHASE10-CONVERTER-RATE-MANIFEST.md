# Phase 10 converter rate manifest

Status: the exact 96/192-kHz converter values and stock board straps are
resolved. The stock hardware cannot switch converter rate under firmware
control. No device mutation is authorized by this artifact.

The fitted 24.576-MHz oscillator gives native integer ratios of 256x at 96 kHz
and 128x at 192 kHz. The pinned Cirrus datasheets identify these as double- and
quad-speed modes for both fitted converters. Rates 32/64 kHz and the 44.1-kHz
family are deliberately outside the implementation scope.

| Rate | CS4272 U8 stand-alone M1:M0 | CS4272 reg 01h bits 7:6 | CS4392 U9 stand-alone M3:M2 | CS4392 reg 01h bits 1:0 |
|---:|---:|---:|---:|---:|
| 48 kHz | `00` or `01` | `00` | `00` | `00` |
| 96 kHz | `10` | `10` | `10` | `01` |
| 192 kHz | `11` | `11` | `11` | `10` |

The official Line 6 P31-1 Main Rev A schematic, sheet 6 `CODECS`, removes the
remaining ambiguity. U8 is assembled in standalone I2S slave mode with M1,
M0, and I2S/LJ tied to DGND. U9 has M3:M0 tied to AGND. Thus the stock board is
hard-strapped for single-speed operation; its own note describes M0 as the
4–50-kHz selection. `CODEC_RESET` is driven from ADSP-21489 DPI13, but reset
control cannot change the values sampled from those grounded mode pins.

The table also records the unused control-port alternative. In control-port mode, entering a
quiet power-down configuration requires CS4272 register `07h = 03h` and CS4392
register `05h = 30h`; the desired register-01 mode is then installed before
clearing each power-down bit. Both SPI formats begin with chip-address byte
`20h`.

The initialized SHARC program does not expose a converter bus writer. Its SPI-A
DMA/service path is the SHARC-to-LPC half of the existing transport and SPI-B
is the return half. There are no direct TWI references and no complete literal
converter transactions. This materially changes the remaining question: find
the board straps rather than continuing to mine SPI-A as if it were a codec
bus. The later schematic proof establishes those straps are fixed low.

Consequently, a firmware-only 96-kHz image would clock the converters in the
wrong speed mode and is not safe to flash. The next gate is a reversible board
modification: restrap U8 M1:M0 and U9 M3:M2 to `10` for 96 kHz, preferably via
GPIO-controlled straps if runtime 48/96 switching is required. A fixed restrap
would require a matched dedicated 96-kHz firmware and would prevent ordinary
48-kHz boot until restored. For 192 kHz both pairs become `11`, but that work
remains behind successful 96-kHz live duplex and exact rollback.

Machine evidence:
`evidence/derived/firmware/phase10/converter-rate-manifest-v1.json`.
Authoritative source:
`evidence/source/schematics/line6-amplifi-tt-p31-1-main-rev-a.pdf`, SHA-256
`80e4927e188a0ac4f02949aad9c33acd8926a328e44e71fa090ad37775a8e58e`.
