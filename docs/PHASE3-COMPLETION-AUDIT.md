# Phase 3 completion audit

Result: **PASS (offline and live firmware gates)**.

| Requirement | Result | Evidence |
|---|---|---|
| seven specified commands | PASS | compiled monitor and actual-C vectors |
| no arbitrary execution/write | PASS | fixed dispatcher; two exact read windows; reset-only AIRCR write |
| framed protocol and 64-byte bound | PASS | C vectors, Python corruption/bounds tests, Rust decoder tests |
| element-aware resident placement | PASS | BOOTCODE `FUN_00001f04`; three parsed descriptors; corrected Ghidra map |
| exact hook/continuations | PASS | `0x1000b97c`, `0x1000b980`, `0x1000b9a8` in fresh stock analysis |
| runtime stack exclusion | PASS | startup literals define stack `0x10016b1c..0x1001711b`, guard through `0x1001731b`, and initial SP `0x1001731c`; payload excludes all three |
| executable/RAM bound | PASS | payload `0x1001731c..0x1001756f`; 2,704 bytes remain |
| protected load elements | PASS | element 1/2 length, destination, and data equality assertions |
| secondary and images 1--9 | PASS | byte equality and hashes in deterministic manifest |
| deterministic container build | PASS | repeated TMF SHA-256 `4fcb63ca...64f3` |
| host client compatibility | PASS | 34 Rust tests, strict Clippy, release build |
| stock rollback | PASS | exact slot-0 restoration with complete physical readback |
| stack-ceiling candidate live state | PASS | normal boot, stock request 1, monitor identity/health, full snapshot, and post-snapshot health passed |

The C harness samples all 256 command bytes, seven sequence boundaries, every
requested length 0--64, CRC/structure, and 16 guard bytes. The logical snapshot
contains the immutable stock portion of the first resident element (excluding
stack, guard, and monitor) followed by the stock SPIFI range; block count is
3,650.

Phase 5 installed the stack-ceiling artifact, verified stock request 1 and
audio before custom traffic, validated the monitor, and captured a complete
baseline. Earlier candidates remain permanently retired.
