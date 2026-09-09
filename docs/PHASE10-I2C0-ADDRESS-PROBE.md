# Phase 10 I2C0 address-only probe

Status: live gate passed; no TCA9536 was installed.

The final deterministic 704-byte RAM agent has SHA-256
`a8eb4517fb6901dca9c9982fd6848d0f5525f364071b64cde69d8f7ffb462c66`.
Command 21 temporarily enabled the LPC I2C0 pins and controller, issued only
the fixed `0x82` address byte (`0x41`, write), bounded every wait, emitted STOP,
and restored every journaled register.

The live reply was:

`49324350000000000800000020000000320000003003000000000000000000000400000004000000000000000000000078000000`

It decodes to result 0, START status `08`, address status `20` (SLA+W NACK),
50 START polls, 816 address polls and 120 STOP polls. Address `0x41` is therefore
unused on the assembled normal-mode bus.

The first probe revision exposed an important rollback bug: an independent
status snapshot found `DAT=04`, because DAT had not been journaled. Command 22
made the single bounded repair `DAT 04 -> 00`; the reply
`49324352000000000400000000000000` verifies it. The final revision journals,
restores and verifies DAT as well. A second live probe produced the same NACK.
An independently loaded status agent then reproduced the complete original
baseline: `SFSI2C0=0`, `CONSET=0`, `STAT=F8`, `DAT=0`, `SCLH=SCLL=4`, and
unchanged base/branch clocks. The loader stopped at generation 18 with zero
error/fault, while TT USB playback and capture remained present.

This closes address collision and exact-controller-rollback gates. It does not
claim an installed expander or authorize an alternate-rate flash.
