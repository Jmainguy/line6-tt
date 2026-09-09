# Phase 10 board clock and converter inventory

Status: physical component identities established from the 2026-09-09 board
photographs; 96/192-kHz hardware feasibility established, firmware path not yet
implemented or live-tested.

## Fitted audio parts

The original-resolution photographs are preserved under
`evidence/source/board-photos-20260909/`. Their readable markings establish:

| Board ref | Fitted part | Function | Photo evidence |
|---|---|---|---|
| U3 | Analog Devices ADSP-21489 | SHARC audio DSP | `codex-clipboard-d9116b9a-3512-4b9e-b3db-13df9de8e8c3.jpg` |
| U8 | Cirrus Logic CS4272-CZZ | stereo ADC + stereo DAC | `codex-clipboard-302caeb6-1277-4e6e-a93d-767c304ac06f.jpg` |
| U9 | Cirrus Logic CS4392-KZZ | additional stereo DAC | `codex-clipboard-36c069be-e173-444c-afba-56877a702b94.jpg` and `codex-clipboard-8dff6bc7-24b7-4786-9642-6af60a324466.jpg` |
| U5 | TXC oscillator marked `24.576` | fixed 24.576-MHz audio clock source | `codex-clipboard-cffce9b4-1d70-4daf-bdeb-0ff55d5aa8de.jpg` |

The CS4272 identity replaces the earlier visual candidate. The CS4392 identity
also establishes that the board has two stereo DAC pairs in silicon: one in U8
and one in U9. It does not by itself assign physical jacks to either pair.

## Authoritative clock capability

The pinned Cirrus datasheets are:

- `evidence/source/datasheets/CS4272_F1.pdf`, SHA-256
  `327f2c90d446aece634ab2c5d6436ca00e75bfc64c27b85dbadf43564cbbbada`;
- `evidence/source/datasheets/CS4392_F1.pdf`, SHA-256
  `9aae39d1ce1464540381429b00e0917c56e9b6ea370f44f86280e0a24dff736a`.

Both parts support single-, double-, and quad-speed PCM operation. Their clock
tables explicitly admit the fitted 24.576-MHz clock at:

| Rate | MCLK/LRCK | Converter mode |
|---:|---:|---|
| 48 kHz | 512 | single speed |
| 96 kHz | 256 | double speed |
| 192 kHz | 128 | quad speed |

Therefore 96 and 192 kHz do **not** require a second oscillator or another
clock family. The fixed oscillator does not directly support the 44.1-kHz
family, which is outside the present implementation target.

## Control and loopback implications

U8 pins 11--13 and U9 pins 8--10 are the multifunction mode/control pins in
the respective datasheets. The photographs show routed copper leaving these
pins rather than local three-bit mode straps. This is strong board evidence
that the control ports are wired, but the photographs do not prove their far
endpoint or chip-select assignment.

The CS4272 supports an internal ADC-to-DAC digital loopback through the LOOP
bit in Mode Control 2 register 07h, but only in Control Port Mode. In SPI mode
its register file is write-only. A mutation is therefore still prohibited
until the SPI-A DMA producer and both chip selects are resolved, so the exact
current register state can be reconstructed and restored without guessing.

## Required 96/192-kHz rewrite

Hardware capability is only the first gate. Stock USB and LPC firmware are
fixed at 48 kHz with a 56-byte asynchronous packet ceiling. Stereo samples use
eight USB bytes per frame (two 32-bit containers), so the nominal packet sizes
are 96 bytes/microframe at 96 kHz and 192 bytes/microframe at 192 kHz. With
the recovered high-speed scheduling rule reserving one sample frame above the
integer quotient, the required endpoint ceilings are 104 and 200 bytes.

The alternate-rate implementation must therefore change one coherent set:

1. USB descriptors and endpoint maximum packet size;
2. all four DMA buffers and occupancy thresholds;
3. LPC I2S0 clocking and transfer cadence;
4. the LPC/SHARC stream contract;
5. SHARC PCG/SPORT speed mode and a reversible physical converter-rate restrap;
6. USB feedback/rate query values;
7. boot-time selection, failure rollback, and rate-specific audio regression.

No descriptor-only experiment is admissible. The first live target is 96 kHz;
192 kHz follows only after the same 96-kHz transaction passes boot, duplex,
audio-quality, recovery, and exact 48-kHz rollback gates.
