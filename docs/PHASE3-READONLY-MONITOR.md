# Phase 3 read-only monitor

Status: **element-aware resident candidate passes the corrected offline gate; live installation pending**.

The monitor is a stateless EP0 service on vendor request `0x69`. IN requests
use `bmRequestType=0xc0`, `wValue=command`, `wIndex=sequence/block`, and
`wLength<=64`. Responses carry `TTM1`, protocol version, command, status,
sequence, body length, up to 48 body bytes, and CRC32.

Commands are `PING`, `GET_CAPABILITIES`, `GET_FIRMWARE_INFO`, `GET_HEALTH`,
`READ_ALLOWED_MEMORY`, `RESET_MONITOR`, and `RESET_DEVICE`. The only device
write is the explicitly confirmed architectural AIRCR reset (`OUT`, command 7,
`wIndex=0x5253`). There is no arbitrary address, execution, or register-write
primitive.

## Correct runtime placement

Comparative BOOTCODE's loader walks explicit `{length,destination,next}`
records. The corrected candidate extends image-0 load element 0 from
`0x10008ee0..0x10016b1b` to `0x10008ee0..0x10016d6f` and places the complete
596-byte payload at `0x1001731c`, above the stock process stack and guard and at
the reset vector's initial stack ceiling. It preserves 2,704 bytes through the
LPC1820 local-SRAM end `0x10018000`. All ARM stacks grow downward, away from
the payload.

The direct hook is at `0x1000b97c`. Request `0x68` exits before it and remains
unchanged. Request 1 resumes at `0x1000b980`; unknown requests resume at the
stock common path `0x1000b9a8`. The wrapper adds 8 bytes of stack and the
compiler reports 40 bytes for `phase3_monitor`.

## Read policy

The logical read snapshot contains only:

1. corrected resident element 0: `0x10008ee0..0x10016d6f` (56,976 bytes);
2. stock MainCode SPIFI: `0x14010000..0x1402d003` (118,788 bytes).

These total 175,764 bytes or 3,662 48-byte blocks; the last block is 36 bytes.
`GET_HEALTH` separately reads CPUID, AIRCR, SHCSR, and IPSR. MMIO with unknown
side effects and all flash/controller/boot ranges remain blocked.

## Deterministic artifact

- decoded image 0: 219,232 bytes, SHA-256 `be16e7f831f36fb1e983662056f1f97f9a3ca0f9ae774f75836c19414464903a`;
- TMF SHA-256: `4fcb63ca8875521b9fdc1c09abbcd6edd3a821ce9849a487c872c961be7e64f3`;
- secondary and images 1--9: exact stock;
- element 1 (`0x10080000`) and element 2 (`0x20001860`): exact stock data and geometry;
- manifest: `evidence/derived/firmware/phase3/primary-tail-candidate/manifest.json`;
- disassembly: `evidence/derived/firmware/phase3/primary-tail-build/disassembly.txt`.

The historical placement failures and the loader correction are recorded in
`PHASE5-FIRST-CANDIDATE-RESULT.md`.
