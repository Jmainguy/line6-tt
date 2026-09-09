# Phase 5 candidate history and corrected placement

Status: **four false placements retired; stack-ceiling candidate passes the offline gate**.

No custom monitor command was sent to the two candidates that faulted on an
ordinary stock request. All failures were bounded, and the latest guarded
rollback restored stock slot 0 with full physical readback; slots 2 and 3 were
already exact stock. The rollback evidence is
`evidence/derived/firmware/phase5/sd-primary-tail-rollback.json`.

## Live-disproven placements

1. A monitor appended to image 0's secondary object was not present in the
   already-installed U6 MainCode bank. Normal boot and stock traffic remained
   healthy, while the sole request `0x69` stalled. No retry was made.
2. A monitor placed at the formerly inferred image-2/image-3 common tail was
   not resident in the normal image-0 callback context. The first stock
   request-1 transaction produced A+D. No request `0x69` was sent.
3. A monitor inserted at decoded primary offset `0x17e08` was also not a load
   element. The first stock request-1 transaction again produced A+D. No
   request `0x69` was sent. This candidate was rolled back exactly.
4. The first element-aware monitor was loaded at its exact runtime address,
   `0x10016b1c`, and booted normally. Stock USB identity and audio queries
   succeeded, but the first stock request-1 version query produced A+D. No
   request `0x69` was sent. Startup constants then proved that `0x10016b1c` is
   a process-stack base, with a `0x600`-byte stack and a following `0x200`-byte
   guard. Runtime stack use had overwritten the correctly loaded monitor.

The common cause was the old assumption that decoded bytes `0x60..primary_end`
map contiguously at `0x10000000`. Comparative BOOTCODE disassembly disproves
that assumption. `FUN_00002110` validates the 52-byte header and CRCs;
`FUN_00001f04` then walks a descriptor chain and copies each element to its own
destination.

## Proven image-0 load chain

Stock image 0 contains three primary elements:

| descriptor | bytes | destination | runtime end | next descriptor |
|---:|---:|---:|---:|---:|
| `0x34` | `0xdc3c` | `0x10008ee0` | `0x10016b1c` | `0xdc7c` |
| `0xdc7c` | `0x9930` | `0x10080000` | `0x10089930` | `0x175b8` |
| `0x175b8` | `0x843` | `0x20001860` | `0x200020a3` | `0x17e07` |

The callback entry formerly labeled `0x100029fc` is therefore `0x1000b8fc`.
Its request decision formerly labeled `0x10002a7c` is `0x1000b97c`. Fresh
element-aware Ghidra analysis independently recovers request `0x68`, request
`1`, and the exact stock continuations at `0x1000b980` and `0x1000b9a8`.

## Corrected stack-ceiling candidate

The corrected builder preserves the complete stock stack/guard reservation and
places the 596-byte payload above the reset vector's initial stack ceiling:

- process stack: `0x10016b1c..0x1001711b`;
- stack guard: `0x1001711c..0x1001731b`;
- reset-vector initial stack ceiling: `0x1001731c` (stacks grow downward);
- payload: `0x1001731c..0x1001756f`;
- remaining local SRAM through `0x10018000`: 2,704 bytes;
- hook: direct four-byte branch at `0x1000b97c`;
- request-1 continuation: `0x1000b980`;
- unknown/common continuation: `0x1000b9a8`.

The builder moves the later descriptors and data in the file, updates every
`next_offset`, and proves that elements 1 and 2 retain identical destinations,
lengths, and data. The secondary payload and decoded images 1--9 remain
byte-identical. All CRC and TMF/L6IA integrity layers are rebuilt and reparsed.

Corrected artifact:

- TMF: `evidence/derived/firmware/phase3/primary-tail-candidate/ToneMatchDesktop_v2_61_00_phase3-primary-tail-monitor.tmf`
- TMF SHA-256: `4fcb63ca8875521b9fdc1c09abbcd6edd3a821ce9849a487c872c961be7e64f3`
- image-0 SHA-256: `be16e7f831f36fb1e983662056f1f97f9a3ca0f9ae774f75836c19414464903a`
- manifest: `evidence/derived/firmware/phase3/primary-tail-candidate/manifest.json`
- loader evidence: `evidence/derived/firmware/spi75-loader-execute.txt`
- corrected stock control flow: `evidence/derived/firmware/element-aware-stock-control-flow.txt`
- exact linked disassembly: `evidence/derived/firmware/phase3/primary-tail-build/disassembly.txt`

The prior element-tail artifact is permanently retired. Only this
stack-ceiling artifact may be installed after its offline audit remains green.
