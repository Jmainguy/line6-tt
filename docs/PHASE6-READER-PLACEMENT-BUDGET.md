# Bounded reader placement budget

Offline build audit, 2026-08-30. No candidate packaged or installed.

## Reproduced baseline

Ran `tools/build_phase6_slot_bridge.sh` twice with
`TT_TASK_SNAPSHOT_EXPERIMENT=1`, using separate first/second directories under
`/tmp/tt-reader-space.FtMxME`. Both builds and their monitor/bridge host tests
passed. Payloads compared byte-identical to each other and to
`/tmp/tt-dsp-tx-verified-20260830/payload.bin`.

Payload extent: 3268 bytes at `0x1001731c..0x10017fe0` (half-open), leaving
**32 bytes** before the existing `0x10018000` linker ceiling. No ceiling or
section guard changed. Main linked contributors from llvm-nm:

| Symbol | Bytes |
| --- | ---: |
| phase6_bridge | 1984 |
| bridge state, including sector buffer | 548 |
| phase3_monitor | 472 |
| tt_crc_update | 44 |

These symbol sizes do not sum to the whole image: wrapper, helpers, constants
and alignment also occupy space. The bridge state is not spare memory; its
sector buffer is part of the working USB installation/rollback mechanism.

## ARM compile-only lifecycle probe

Added `tests/read_lifecycle_arm_probe.c`, deliberately outside all firmware
build scripts. It retains prepare, admitted, reply, poll and disconnect
operations and asserts the lifecycle state is 28 bytes. Built with clang
for armv7m-none-eabi, Cortex-M3 Thumb, `-Oz -ffreestanding -fno-builtin`,
without LTO, stack protector or unwind-table options enabled. Output in
`/tmp/tt-lifecycle-arm.Xb6ixD/lifecycle.o`:

- `.text`: **236 bytes**;
- `.bss`: **28 bytes**;
- individual compiler stack estimates: prepare/reply 16, admitted 8,
  poll/disconnect 0 bytes (not full caller-chain stack bounds).

The object also contains 48 bytes of ARM exception-index metadata; the
production linker discards such sections. This object is not loadable
firmware and its `.bss` is not packaged or initialized by the bridge build.
The state must eventually be placed explicitly in an audited, initialized
region; do not bypass the production no-unpackaged-data check.

This standalone code+state footprint is 264 bytes, 232 beyond current free
space, **before** frame ownership, request-ID reservation, reply parser/hook,
USB commands, admission/kick logic and any mailbox. It is a measured probe,
not a theoretical lower bound: final inlining/LTO and adapter callsites may
change code size. There is no claim that the full reader needs only 264 bytes.

## Next placement work

Measure code-sharing opportunities in the existing bridge without removing
diagnostic commands, weakening validation or sacrificing USB rollback. If
insufficient, prove another code/state region using loader, startup and
runtime ownership evidence. Do not use the stack guard, sector buffer,
unallocated-looking task slots or an unverified SRAM tail as scratch space.
Transport ownership and ID/reply integration gates remain open regardless
of whether a smaller build can be produced.
