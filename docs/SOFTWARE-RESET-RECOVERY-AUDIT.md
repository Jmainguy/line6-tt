# Software reset and recovery-entry audit

## Live result

The monitor's explicitly confirmed device-reset command writes Cortex-M AIRCR
`SYSRESETREQ` (`0x05fa0004`) after a DSB. On the first bridge image this once
returned after roughly 36 seconds, but on the Phase 6 snapshot activation it
disconnected USB, left A+B+C lit, and did not re-enumerate during a bounded
60-second observation. A physical power-button restart then booted the same
already-committed image normally. Therefore AIRCR is **not** accepted as a
reliable TT board reset or firmware-activation mechanism.

The Rust CLI now rejects `monitor-reset --device` before opening USB. The
firmware command remains present for protocol compatibility but must not be
issued live.

## What is and is not established

- Established: AIRCR can reset the LPC core far enough to disconnect USB.
- Established: it does not reliably reset/reinitialize the complete TT board.
- Established: the resulting stall did not imply a corrupt MainCode slot; a
  physical restart booted that exact, physically verified slot.
- Not established: a stock MainCode API for a complete board reboot.
- Not established: a software flag or command that selects RecoveryCode.
- Static evidence places Tone+Tap recovery selection below ordinary MainCode;
  no recovery-selection contract has yet been recovered from the supplied
  MainCode, RecoveryCode, desktop updater, or mobile updater artifacts.

## Gate for a future command

A software reboot or recovery-entry command may be enabled only after static
evidence identifies all of its board-level reset and boot-selection effects.
It must have an explicit host confirmation, preserve the USB slot bridge and
stock Tone+Tap recovery, and pass repeated normal/recovery transitions without
requiring an SD-card operation. Guessing with RGU, watchdog, GPIO, backup
register, or boot-pin writes is outside this gate.
