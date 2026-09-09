# USB slot bridge v3

V3 replaces the failed arbitrary-memory request-1 experiment with a storage-
aware update service. Its purpose is to make subsequent firmware development
USB-only while retaining Tone+Tap recovery and a byte-exact stock rollback.

Phase 1 and the read-only monitor acceptance are complete. The resident SD ABI
is now bound into a deterministic offline candidate. It has not yet been
installed into MainCode slot 0 with full physical readback; the remaining
acceptance is normal boot and one stock-to-stock USB transaction.

## Non-negotiable boundaries

- Preserve stock request 1 byte-for-byte. V3 uses vendor request `0x69`.
- Never accept a CPU address, U6 offset, raw SD sector, or arbitrary length.
- Permit only the immutable slot table below.
- V3 cannot erase/program U6 or change boot straps, OTP, ROM, or protection.
- Every EP0 transfer is at most 64 bytes. Status is a fixed 32-byte `TTB3`
  record; bounded raw reads are protected end-to-end by host SHA-256 and exact
  byte comparison.
- A write requires the physical source SHA-256 at the Rust boundary, complete
  staged physical SHA-256, decoded image CRCs, outer-slot CRC, and a separate
  explicit commit command.
- Power loss before commit leaves the active slot untouched. Power loss during
  commit must remain recoverable through unchanged RecoveryCode/Tone+Tap.

## Fixed storage policy

The first implementation exposes only:

| Logical object | Active SD range | Maximum envelope | Policy |
|---|---:|---:|---|
| MainCode 0 | `0x08000000` | `0x00400000` | read, stage, commit |
| Factory stock slot-0 envelope | host-pinned hash | 217,100 bytes | rollback source |

No model, DSP, preset, working-state, Bluetooth-state, or U6 region is exposed
for writes in v3. A reserved, bootloader-ignored zero region must be proven by
the resident storage implementation before selecting a staging offset. The
staging region is the four-MiB range at `0x0a000000`, after the final working
object ends at `0x09c6ce93`. Both independent acquisitions and the rebuilt
stock card prove that complete range is zero. The complete card scan proves all
remaining bytes to physical end are zero as well.

## Protocol

V3 deliberately uses the existing setup fields plus one raw EP0 packet. The
command is `wValue`, the sequential packet number is `wIndex`, and `wLength`
is capped at 64. No CPU address or sector number crosses USB.

Commands:

| ID | Name | Mutates state | Meaning |
|---:|---|---|---|
| `0x10` | `BEGIN_STAGE` | volatile metadata | bind length and current active CRC after host SHA confirmation |
| `0x11` | `WRITE_STAGE` | staging only | sequential 1--64 byte packet; firmware writes complete 512-byte sectors |
| `0x12` | `VERIFY_STAGE` | no | reread and validate slot, primary, and secondary CRC layers |
| `0x13` | `COMMIT` | active slot 0 | copy payload sectors first and boot-visible header last |
| `0x14` | `ABORT` | volatile metadata | discard transaction state |
| `0x15` | `STATUS` | no | fixed policy, transaction state, error, length, and CRC |
| `0x16` | `READ_ACTIVE` | no | bounded packet index within MainCode slot 0 only |
| `0x17` | `READ_STAGE` | no | bounded packet index within the staging region only |

`WRITE_STAGE` is rejected unless packets are sequential, non-overlapping, and
cover the declared envelope exactly. The Rust client physically rereads and
byte-compares staging, calculates SHA-256, and makes commit a separate command
requiring that exact staged SHA-256. It then rereads active MainCode and
requires the same SHA-256 before reporting success.

## Recovered resident firmware evidence

The earlier contiguous import incorrectly hid the SD/MMC driver. Element-aware
image-0 analysis now proves the complete resident API without inventing a new
controller driver:

- `FUN_1000d09c(buffer, sector, count)` issues SD commands 17/18 and is the
  bounded single/multi-sector read API;
- `FUN_1000d184(buffer, sector, count)` issues SD commands 24/25 and is the
  bounded single/multi-sector write API;
- `FUN_1000c7d4()` and `FUN_1000c800(buffer)` acquire/release the stock
  512-byte transfer buffer;
- `FUN_1000d26c(destination_sector, source_sector, count)` copies sectors
  through those APIs and the stock buffer;
- both transfer functions validate capacity, serialize with the stock lock,
  construct DMA descriptors, wait for completion, and return errors.

Evidence is retained in `phase6-sdmmc-functions.txt`,
`phase6-sd-api-callers.txt`, and `phase6-sd-buffer-copy.txt`. Completed offline
gates include:

1. direct zero proof for the staging range in both acquisitions and rebuilt stock;
2. binding and native host mocking of recovered SD calls without touching U6;
3. retained stack-ceiling placement and request `0x69` hook;
4. immutable firmware constants that expose only active MainCode and staging;
5. deterministic candidate, exact protected-image comparisons, linked
   disassembly, 85 Python tests, 36 Rust tests, strict Clippy, and release build.

The linked payload is 2,532 bytes at `0x1001731c..0x10017cff`, leaving 768
bytes below the local-SRAM ceiling. (Rebuild the manifest for authoritative
hashes and sizes if source changes.) RecoveryCode and images 1--9 are exact.

The related-device evidence already proves that U6 offsets `0x10000` and
`0x40000` are the MainCode and RecoveryCode SPIFI secondary banks. That narrows
the missing analysis to the TT-specific bootcode prefix/resident ABI rather
than requiring another blind request experiment.

## Acceptance before first USB-only iteration

- deterministic firmware and host builds;
- exact codec/reference-state vectors from `tools/slot_bridge_v3.py`;
- mock protocol tests for fragmentation, replay, CRC failure, disconnect,
  out-of-order chunks, wrong source hash, failed stage verification, and failed
  commit reread;
- stock request 1 and request `0x68` paths byte-identical;
- RecoveryCode and U6 bootcode protected from writes;
- one stock-to-stock slot-0 transaction over v3 with complete physical hash;
- normal boot, audio/control checks, Tone+Tap boot, and v3 rollback to the exact
  pinned stock slot-0 hash.

Only after this acceptance may v3 carry experimental MainCode builds without
removing the card.

All acceptance items passed on 2026-08-30. The first transaction staged and
committed the byte-identical active bridge envelope, SHA-256
`403d8c6a8e1ed72804b54e0510d290081756636afd301521df7b82a1626656fe`.
Normal boot, simultaneous playback/capture, software and physical reset, and
Tone+Tap inventory/teardown all passed. USB-only MainCode iteration is enabled.
