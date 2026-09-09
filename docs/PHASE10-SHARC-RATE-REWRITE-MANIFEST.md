# Phase 10 SHARC rate rewrite manifest

The final active TT 2.61 audio initializer calls PCG-A setup at PM `0x8cf17`.
It first disables/clears the PCG registers and then writes:

| Mode | `PCG_CTLA0` | `PCG_CTLA1` | `PCG_PW1` | Fs divisor | SCLK divisor |
|---|---:|---:|---:|---:|---:|
| Stock 48 kHz | `0xc0000200` | `0xc0400008` | `0x01000100` | 512 | 8 |
| Candidate 96 kHz | `0xc0000100` | `0xc0200004` | `0x01000080` | 256 | 4 |
| Candidate 192 kHz | `0xc0000080` | `0xc0100002` | `0x01000040` | 128 | 2 |

These values follow directly from the fitted 24.576-MHz master clock. PCG-A
generates a 64-Fs serial clock, a half-frame-width frame sync, and uses the
external DAI clock source. Re-deriving the 48-kHz row exactly reproduces all
three stock words, providing a closed check on the field interpretation. The
upper half of shared `PCG_PW1`, used by PCG-B, is preserved.

The load/write instruction pairs are:

- `PCG_CTLA0`: PM `0x8cf20` / `0x8cf21`
- `PCG_CTLA1`: PM `0x8cf1c` / `0x8cf1d`
- `PCG_PW1`: PM `0x8cf1e` / `0x8cf1f`

This is a component manifest, not a flashable patch. Changing only these words
would clock the SHARC serial path faster while leaving converter speed mode,
SPORT/DMA scheduling, LPC DMA cadence, USB negotiation and rate-sensitive DSP
behavior unresolved. Such a partial patch is prohibited. The exact LPC I2S0
initializer is now separately proven to be a 32-bit stereo slave consuming the
external 64-Fs clock, so its fractional clock-divider registers do not require
rate-specific values.

The first coherent implementation target is 96 kHz. The 192-kHz row remains a
derived candidate until 96 kHz passes boot, enumeration, sustained duplex
audio, channel identity, clean-guitar, restart/recovery, and exact-stock
rollback gates.

Machine-readable evidence is
`evidence/derived/firmware/phase10/sharc-rate-manifest-v1.json`, SHA-256
`9995d7a6b558213ceb8e44091746893468dc63d10d729e6267284145bb26e1a8`.
