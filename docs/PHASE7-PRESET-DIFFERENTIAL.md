# Phase 7 preset differential

Status: **A-to-D live mapping complete; USB control pending.**

On 2026-09-01 the installed volatile-agent loader captured two identical
snapshots while front-panel A was selected.  After the user pressed the Tone
button once, front-panel B lit and two more snapshots were identical to each
other.  Relative to A, B changed effect shadow byte 1 from 0 to 1 and advanced
all four DSP transmit cursors by 30,500 bytes.  No I2S or audio-ring descriptor
field changed.

Firmware instructions at `0x100864a4` load three literal pointers:

| literal | live state | role established by instructions |
| --- | --- | --- |
| `0x100864e8` | `0x100054d4` | logical preset selection |
| `0x100864ec` | `0x100162bc` | `(selection >> 2) + 1` |
| `0x100864f0` | `0x100162b8` | `(selection >> 2) + 1` |

The read-only discovery agent v2 added fixed reads of only these three words.
Its live B result was `[1, 1, 1]`, confirming front-panel B maps to logical
selection 1.  The old ADS1 evidence remains readable; ADS2 adds the three
words and retains whole-record CRC protection.

Evidence:

- `evidence/acquisitions/phase7-20260901/normal-00.ads` (A, ADS1)
- `evidence/acquisitions/phase7-20260901/preset-b-immediate.ads` (B, ADS1)
- `evidence/acquisitions/phase7-20260901/preset-b-settled.ads` (B, ADS1)
- `evidence/acquisitions/phase7-20260901/preset-b-v2.ads` (B, ADS2)
- discovery agent v2 SHA-256
  `8774e67cb57d5c462345f890e62c1e8b0bd5b8501291485b6ab1d0cf56b235cb`

This establishes observation only.  It does not authorize direct calls to the
blocking stock preset loader from USB context.  Phase 8 requires an
asynchronous, allow-listed command with original-state journal, verified
readback and timeout rollback.

## B-to-C result

One further front-panel press selected C.  Two ADS2 snapshots were identical
and reported preset words `[2, 1, 1]`, confirming C maps to logical selection
2.  Relative to B, effect shadow 0 changed 0 to 1, shadow 1 changed 1 to 0,
and all four DSP transmit cursors advanced by 32,696 bytes.  I2S and audio-ring
descriptor fields again remained unchanged.

- `evidence/acquisitions/phase7-20260901/preset-c-immediate.ads`
- `evidence/acquisitions/phase7-20260901/preset-c-settled.ads`

## C-to-D result

The final press selected D.  Both ADS2 captures were identical and reported
preset words `[3, 1, 1]`, confirming D maps to logical selection 3.  Relative
to C, effect shadow 0 changed 1 to 0, shadow 1 changed 0 to 1, and all four DSP
transmit cursors advanced by 29,456 bytes.  I2S and audio-ring descriptors
again remained unchanged.

- `evidence/acquisitions/phase7-20260901/preset-d-immediate.ads`
- `evidence/acquisitions/phase7-20260901/preset-d-settled.ads`

The complete current-bank front-panel mapping is therefore A/B/C/D = logical
selection 0/1/2/3.  This is directly observed state, not an inference from LED
labels or transmitted-byte counts.
