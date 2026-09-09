# Phase 10 I2C0 live read-only baseline

Status: deterministic read-only agent passed live and restored cleanly.

The final 244-byte agent is SHA-256
`a8a39aa07ea367196353b859d353572ae5fc46780bae72b75a5c0b9488474895`.
It reads only the exact I2C0 register block, correct `SFSI2C0` register, and the
associated base/branch clock configuration. It contains no MMIO store path.

At normal boot, generation 7 returned:

```text
magic=I2C0
SFSI2C0[0x40086c84]=0x00000000
CONSET=0x00000000
STAT=0x000000f8
DAT=0x00000000
ADR0=0x00000000
SCLH=0x00000004
SCLL=0x00000004
CONCLR(read-only observation)=0x00000000
MMCTRL=0x00000000
BASE_APB1_CLK=0x09000800
CLK_APB1_I2C0_CFG=0x00000001
CLK_APB1_I2C0_STAT=0x00000001
```

Raw reply:

```text
49324330000000000800000000000000f800000000000000000000000400000004000000000000000000000000080009010000000100000001000000
```

The controller is in the documented idle state `F8`, but I2C enable is clear
and both pin input receivers are disabled. This is stronger than merely finding
no direct firmware references: normal stock mode is not actively using I2C0.
The branch/base clock state is retained, so a bounded probe must configure the
pin receiver, controller timing and enable state itself, then restore every
captured register it is allowed to change.

The agent stopped at generation 8 with loader state/error/fault all zero. USB
device `0e41:5064` remained enumerated. No I2C START, address, data, reset,
clock, or pin write occurred.

Sources: NXP UM10430 Rev. 3.1 SHA-256
`c93f66ac73c4a74bd4bab58cb89e1834869ee087ee5307ba5653af720df2e62d`
and the official Line 6 schematic.
