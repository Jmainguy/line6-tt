# Phase 10 LPC I2S rate path

The exact TT 2.61 LPC payload initializes I2S0 at Thumb address `0x10006568`.
The hash-pinned instruction bytes and literal pool write:

| Register | Value | Meaning |
|---|---:|---|
| DAO | `0x7e3` | stereo, 32-bit, slave, 32-clock half-frame |
| DAI | `0x7e3` | stereo, 32-bit, slave, 32-clock half-frame |
| TXMODE | `6` | four-pin/shared timing; transmitter uses RX clock |
| RXMODE | `0` | ordinary receive timing input |
| TXRATE / RXRATE | `0` / `0` | LPC fractional MCLK generators stopped |
| TXBITRATE / RXBITRATE | `0` / `0` | LPC bit-clock dividers unused |

The NXP UM10430 definitions therefore prove that LPC I2S0 is not the clock
master. It consumes the externally supplied serial clock and word select while
preserving a 32-bit stereo, 64-serial-clock frame.

This removes an unnecessary item from the register rewrite: neither the LPC
fractional-rate nor bit-rate divider needs a new value for 96 or 192 kHz.
However, the incoming cadence doubles or quadruples. GPDMA servicing, memory
rings, USB endpoint production/consumption, feedback, and host negotiation
must still sustain that cadence coherently.

Machine evidence:
`evidence/derived/firmware/phase10/lpc-rate-path-v1.json`, SHA-256
`c73133d42f678e7adeb8e25b644448c8f8b1dd2a1bdd07e0c728607864d6a082`.

