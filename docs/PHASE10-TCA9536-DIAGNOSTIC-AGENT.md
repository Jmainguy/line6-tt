# Phase 10 TCA9536 read-only diagnostic agent

Status: deterministic offline gate passed; not uploaded because no expander is
installed.

The 950-byte Cortex-M3 volatile agent has SHA-256
`c30e2fd80d6ee7a29f54f5371619260e92dcc809739226b675c4d4f96dd4bfbf`.
It links the concrete bounded LPC I2C0 transport into command 23 and reads only
TCA9536 registers input `00h`, output `01h`, configuration `03h`, and special
function `50h`, in that order. It performs no TCA register write and has no
rate-state command.

The 36-byte `TCAR` response records overall result, completed-register count,
LPC transport error, final controller status, and all four register values.
Each individual read restores the exact live-proven LPC controller baseline;
interrupts remain masked across the four-read snapshot. Maximum compiler stack
usage is 56 bytes. Two builds are byte-identical and no undefined symbol remains.

After physical installation and successful passive/voltage/stock-audio checks,
this is the first agent permitted for upload. Expected fresh-device values are
output `FF`, configuration `FF`, and special function `00`; input bits depend
on the external fail-low network and must show bits 1:0 as `00`. Any NACK,
unexpected register value, timeout, restoration failure, or audio regression
stops bring-up before a mutating command is built or sent.
