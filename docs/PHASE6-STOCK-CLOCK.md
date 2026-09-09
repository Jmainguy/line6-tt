# Stock deadline clock evidence

## Vector path resolved; offline helper wired

The stock bytes at `10008f3c` contain `100168f5`: Thumb handler `100168f4`
in vector slot 15 of the table at `10008f00`. Startup `10009044..10009048`
loads literals `e000ed08` and `10008f00` and installs that table. This resolves
the missing direct-call reference: delivery is through the vector, not a BL.
Raw startup also confirms r2=0xb4 followed by r3=r2 before calling `100094c8`;
that initializer preserves r3 and passes it with r1=10 to timer setup.
Reload is therefore 1799 on this path. This does not by itself prove the
live core frequency or software-counter cadence under interrupt masking.

`tests/reply_dispatch_arm_probe.c` now samples `10000008` after saving
PRIMASK and disabling interrupts, calls the inlined borrowed adapter, executes
DMB, and restores the saved mask. Its four-argument ABI matches the assembly
receive hook. No unconditional interrupt enable and no out-of-line calls are
generated. This helper requires privileged execution, no NMI/HardFault
lifecycle access and the same exclusion in submission/poll/revocation; those
integration and installed-task assumptions remain gates.

The combined offline `--with-reply-hook` build includes the real helper and
38-byte interception assembly, not the pass-through helper. Code totals
1390 bytes in the second tail (354 free), with near/state unchanged. The
helper's 40-byte frame plus hook's 24-byte save totals 64 additional bytes
before exception stacking; available receive-task stack is still unproved.
No live install, clock measurement, or reader submission was performed.

Additional evidence: `clock-startup-vector-raw.txt`, `stock-wait-clock-raw.txt`.
The instruction-pinned test now covers the vector and table installation.

Offline disassembly found a concrete clock candidate, without touching the TT.
The stock leaf getter at `10009438` loads the aligned low word at `10000008`
and returns, with no calls or stack frame. The RTOS initializer `100094c8`
zeros this word and its high word at `1000000c`.

`100168f4` enters the stock critical section, reads that pair, adds one with
carry, and stores it at `10016930`. Its task-wakeup loop calls the same getter
and compares task deadline `+0x20` against it. Stock wait routine `100168ac`
also uses the getter to construct those deadlines. This is an actual stock
deadline counter, not the adjacent cycle accumulator: that separate pair at
`10000068` accumulates differences sampled from `e0001004`.

SysTick setup `100095b4` writes control=6 and reload=(r0*r1)-1;
`100095c8` subsequently ORs control with 1. Initialization supplies r1=10;
its caller supplies the fourth initializer argument as 0xb4 in the current
decompile. Do not infer milliseconds from those constants. The interrupt
vector/delivery path to `100168f4`, actual cadence, and whether initialization
or another writer can reset the counter during an active reader epoch still
need proof. The reference database returned no direct callers of `100168f4`;
an interrupt-vector reference must be resolved from actual bytes, not invented.

Candidate integration is a low-word read under the same lifecycle critical
section used by submission/reply/poll. It would avoid a timer reconfiguration
or a new ISR, but is not implemented or approved here. Use raw counter units
until cadence is established. Long interrupt masking can delay software ticks,
so this is not yet proof of a wall-clock response bound.

Evidence under `evidence/derived/firmware/phase6/`:

- `clock-register-references.txt`, `systick-setup-callers.txt`,
  `systick-nearby-raw.txt`;
- `stock-tick-counter-references.txt`, `stock-clock-update-raw.txt`,
  `stock-clock-update-callers.txt`, `rtos-initializer-callers.txt`.

`tests/test_stock_clock_evidence.py` pins the getter, update, literals and
timer setup against the full stock image hash. Ghidra's attempted analysis
at `10016854` was inside another function and failed; the earlier
`rtos-tail-functions.txt` is partial and is not clock evidence. No live clock
measurement, firmware installation, or Phase 6 gate completion is claimed.
