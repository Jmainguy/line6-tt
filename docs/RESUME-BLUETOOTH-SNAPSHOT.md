# Reboot checkpoint — 2026-08-31

User requested a reboot opportunity. No device writes, firmware installation,
active build/test process, or USB transaction was started in this turn.
The installed TT firmware has not changed in this work.

## Implemented locally, NOT built/tested/installed yet

- `firmware/phase6-slot-bridge.c`: optional BTR1 command 0x2f, exact
  request 0x69/c0, phase 1, response length 12, packet indices 0..517.
- Index 0 reads selector byte at 0x100007d2; index 1 reads raw pointer
  at 0x10008838 without following it. Indices 2..517 read words across
  the two fixed receive slots, 0x20000000..0x20000810 (exclusive end).
- Signature BTR1, echoed u32 index, u32 value; explicitly non-atomic.
- Build flag `TT_BLUETOOTH_WORD_EXPERIMENT`, default off, added to
  `tools/build_phase6_slot_bridge.sh`.
- Candidate builder accepts `--with-bluetooth-word`, resets flag to zero
  during baseline reproduction, records it in manifest.

## Next steps

1. Add command-bound execution tests: every valid word, corrupt selector and
   pointer, invalid index/length/direction/phase/request, no source writes.
   Ensure test build environments explicitly clear the new opt-in flag.
2. Add native Rust BTR1 decoder/acquisition and guarded `bluetooth-dump` CLI.
   Fixed acquisition size; no pointer following, retries or atomicity claims.
3. Reproduce candidate twice retaining installed DTX1/SWV1/CBR1/AHW1 and
   relocated monitor. Test packaged image, old commands and rollback before
   any installation. Preserve actual current runtime rollback, not merely
   the older generic candidate-builder baseline.
4. Re-enumerate hardware after reboot; never reuse old USB bus/device IDs.
   Do not send software-reset or arbitrary memory-read commands.

Already completed: UART attribution correction and bounded offline iWRAP
frame decoder, with 32 passing related tests. See
`PHASE6-IWRAP-RECEIVE-BOUNDS.md` and `PHASE6-UART-ATTRIBUTION.md`.
Phase 6 and the overall phases 3–10 goal remain incomplete.
