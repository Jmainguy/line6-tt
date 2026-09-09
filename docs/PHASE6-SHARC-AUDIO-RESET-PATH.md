# Phase 6 SHARC audio reset path

Status: **static reset reachability and zero provenance proven.**

At main-program address `0x8e649`, a delayed direct control transfer targets
the SRU-low routine at `0x8ccdf`. At `0x8e64c`, the next delayed direct transfer
targets the PCG reset routine at `0x8cf09`.

The latter writes `M5` to `PCG_CTLA0`, `PCG_CTLB0`, `PCG_CTLC0`,
`PCG_CTLA1`, `PCG_CTLB1`, `PCG_CTLC1`, `PCG_PW1`, `PCG_PW2`, `PCG_SYNC1`,
and `PCG_SYNC2`. Both startup register-init paths assign `M5 = 0`, at
`0x8c6cd` and `0x8c6fe`, and no decoded assignment changes `M5` before the
reset routine. Thus these are statically proven zero writes, not merely
references to PCG registers.

This proves a reachable reset edge inside the main program and its use by the
packed initializer. The expanded packed-program audit now also proves the
normal startup call at `0x9093c` to the exact packed entry containing this
reset, followed by constant PCG-A configuration. It still does not report
post-initialization live values.
