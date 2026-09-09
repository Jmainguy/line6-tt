# Phase 2 completion audit

Status: **SUPERSEDED / historical only**.

The 2026-08-30 result below passed its then-defined checks, but its contiguous
image mapping was subsequently disproved by comparative BOOTCODE disassembly.
Do not build or install its candidate. The corrected callback is `0x1000b8fc`,
the hook is `0x1000b97c`, and the current payload starts at `0x1001731c`; see
`PHASE5-FIRST-CANDIDATE-RESULT.md`.

Historical result: **PASS (static/offline gate)** on 2026-08-30.

| Gate item | Result | Evidence |
|---|---|---|
| normal initialization host | PASS | existing registered callback `0x100029fc`, pointer `0x1000eec8`; no new init hook |
| request dispatcher and stream ABI | PASS | recovered callback registers/arguments and companion synchronous vtable dispatch |
| RTOS ABI impact | PASS | no new task/RTOS call; linked wrapper has no stack adjustment or persistent state |
| watchdog/reset ABI | PASS | no-touch WWDT policy; architectural SYSRESETREQ contract recorded for Phase 3 |
| cache requirement | PASS | boot-time-only SPIFI code change; no runtime self-modification; live-write cache requirement explicitly blocked |
| executable bounds | PASS | 4-byte hook, referenced-free 8-byte veneer, 32-byte append; 12,252 bank bytes remain |
| RAM bounds | PASS | zero new static, heap, or additional stack bytes |
| USB namespace | PASS | setup dispatcher accepts only `0x01`/`0x68`; `0x69` reserved and still rejected |
| update isolation | PASS | request-`0x68` branch precedes hook and is byte-identical |
| exact disassembly | PASS | linked LLVM disassembly plus stock instruction evidence |
| changed-byte/rollback ledger | PASS | generated JSON covers code, append, lengths, CRCs, containers, and stock restore |
| later image preservation | PASS | builder reparses archive and verifies decoded images 1--9 byte-identical |
| live safety | PASS | no custom/request-`0x69`/Begin/command-7 transmission |

Artifacts:

- `firmware/phase2-monitor-host.S`
- `firmware/phase2-monitor-host.ld`
- `tools/build_phase2_monitor_host.sh`
- `tools/build_phase2_candidate.py`
- `evidence/derived/firmware/phase2/monitor-host-build/disassembly.txt`
- `evidence/derived/firmware/phase2/candidate/changed-byte-ledger.json`
- `docs/PHASE2-SAFE-MONITOR-HOST.md`

Verification performed:

- linked Cortex-M3 hook/veneer/wrapper and dumped exact bytes/disassembly;
- rebuilt image 0, L6IA, and TMF and reparsed all integrity layers;
- 60 Python `unittest` tests passed; one pytest-authored module was not imported
  because pytest is absent from this host (its 11 tests previously passed and
  its source was unchanged in this phase);
- 30 Rust tests passed;
- `cargo clippy --all-targets -- -D warnings` passed.

The Phase 3 gate remains closed until the first monitor is implemented,
statically reviewed, malformed-message tested, and produced as a deterministic
candidate. Phase 2 completion is not installation approval.
