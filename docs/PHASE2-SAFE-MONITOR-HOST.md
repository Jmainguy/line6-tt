# Phase 2 safe monitor host

Status: **historical analysis; all old runtime placements and addresses are superseded**.

Comparative BOOTCODE later proved that image 0's primary object is a chain of
three explicit load elements. The former contiguous mapping was false. Runtime
addresses below that begin `0x1000...` are therefore historical and must not be
used. The callback ABI and relative request decision pattern remain useful, but
the corrected callback is `0x1000b8fc`, the hook is `0x1000b97c`, and the
current payload begins `0x1001731c`. The authoritative correction is
`PHASE5-FIRST-CANDIDATE-RESULT.md`; this document remains only as an audit trail
of the disproven assumptions.

This phase establishes where a future read-only USB monitor can execute without
guessing about the update path, RAM ownership, or image boundaries. The offline
candidate deliberately implements no monitor command. Request `0x69` returns
the same rejection result as an unknown stock request.

## Pinned inputs and reproducibility

- Stock TMF: `ToneMatchDesktop_v2_61_00.tmf`, SHA-256
  `0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4`.
- Decoded stock image 0: 216,588 (`0x34e0c`) bytes, SHA-256
  `3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e`.
- Corrected resident load elements: `0x10008ee0..0x10016b1b`,
  `0x10080000..0x1008992f`, and `0x20001860..0x200020a2`.
- Correct sparse secondary: runtime `0x14010000..0x1402d003`, 118,788 bytes,
  SHA-256 `7311b634...f7dec6`.
- Hardware reference: official NXP UM10430 Rev. 3.1, SHA-256
  `c93f66ac...e62d`.
- Toolchain: Clang/LLD/LLVM 22.1.8 and Ghidra 12.1.3. The Ghidra archive was
  checked against its published SHA-256 before extraction.

Run `python3 tools/build_phase2_candidate.py` from the repository root. It
rebuilds the linked components, checks all expected stock bytes and bounds,
rebuilds every integrity layer, reparses the result, and writes the ledger.

## Normal-image hook and USB callback ABI

The callback was formerly, and incorrectly, mapped as `0x100029fc`; its
function pointer occurs at `0x1000eec8`. This is a safer host than adding a new
initialization call: USB registration, controller lifetime, and EP0 ownership
remain stock.

The callback ABI recovered from the stock body is:

- `r6 = (setup_word >> 8) & 0xff`, the `bRequest` byte;
- `r8 = param_4`, the USB core-owned EP0 data pointer;
- `r7 = param_5`, the returned transfer-length pointer;
- `r4 = wLength`;
- `r5 = callback phase` (`1` for the IN preparation path and `2` for OUT data);
- return `0` means unhandled/rejected and return `1` means handled.

The companion USB engine `0x1008616c` invokes the class/vendor callback through
the USB object vtable (`object+0x150`, callback at vtable offset `0x34`). It is a
synchronous callback in the existing USB engine, not a new task entry.

The host wrapper therefore creates no RTOS task, queue, mutex, timer, heap
allocation, or interrupt handler. It preserves the active callback frame and
uses only caller-saved `r12`. Its linked code contains no `push`, `pop`, `sp`
adjustment, load/store through a new RAM address, SVC, or interrupt-mask
instruction. The occupied new RAM range is consequently the proven empty set:
**zero static bytes, zero heap bytes, and zero additional stack bytes**. A Phase
3 command handler must continue this property or separately prove a stack and
buffer bound.

## Request namespace and update-path isolation

The complete normal callback compares `bRequest` only with `0x68` and `0x01`.
All other values return zero. The scalar `0x69` seen in a companion initializer
is an internal ULPI/PHY register argument, not a setup-request comparison.
Request `0x69` is therefore reserved for the monitor.

The hook is after the `0x68` comparison and branch. Every instruction in the
stock updater/editor request-`0x68` path remains byte-for-byte unchanged and
never executes the veneer or wrapper. No Phase 2 tool transmits request `0x68`,
Begin, command 7, request `0x69`, or any custom payload.

## Executable placement

Three disjoint ranges are occupied:

**Historical/disproved placements follow; none are installable.**

| Purpose | Runtime range | Size | Placement proof |
|---|---:|---:|---|
| dispatcher branch | `0x10002a7c..0x10002a7f` | 4 | replaces exactly the request-1/unknown decision |
| absolute veneer | `0x10000250..0x10000257` | 8 | first half of a 16-byte zero run between complete functions; Ghidra reports zero references to `0x10000250..0x1000025f` |
| request wrapper | `0x1402d004..0x1402d023` | 32 | appended at the exact prior secondary end within MainCode |

The MainCode bank ends at `0x14030000`; the candidate leaves 12,252 bytes from
`0x1402d024` through `0x1402ffff`. The next known RecoveryCode bank begins at
`0x14040000`, so neither the erased inter-bank range nor RecoveryCode is used.

## Exact original and patched control flow

Stock at `0x10002a7c`:

```text
10002a7c  01 2e        cmp r6,#1
10002a7e  10 d1        bne 0x10002aa2
```

Candidate:

```text
10002a7c  fd f7 e8 bb  b.w 0x10000250
10000250  df f8 00 f0  ldr.w pc,[pc,#0]
10000254  05 d0 02 14  .word 0x1402d005

1402d004  01 2e        cmp r6,#1
1402d006  05 d0        beq 0x1402d014
1402d008  69 2e        cmp r6,#0x69
1402d00a  06 d0        beq 0x1402d01a
1402d00c  00 25        movs r5,#0
1402d00e  df f8 0c c0  ldr.w r12,[pc,#12] ; 0x10002aa9
1402d012  60 47        bx r12
1402d014  df f8 08 c0  ldr.w r12,[pc,#8]  ; 0x10002a81
1402d018  60 47        bx r12
1402d01a  f7 e7        b 0x1402d00c
```

Request 1 resumes at the first untouched stock instruction after the replaced
decision. Unknown requests and reserved request `0x69` set the stock result
register to zero and resume at the common stock epilogue. `r12` is
caller-saved under AAPCS and the resumed paths do not depend on its old value.

## Watchdog, reset, and cache rules

UM10430 identifies the LPC18xx watchdog as WWDT and states that it cannot be
reset by software. A wrong feed can itself cause reset. No proven shipped WWDT
wrapper was found in the replaceable normal image; apparent `0x40080000` words
include constant-table data and are not sufficient evidence of MMIO access.
The host therefore makes the stronger safe choice: it neither configures nor
feeds WWDT and performs only bounded synchronous work.

The future `RESET_DEVICE` primitive is the architectural Cortex-M3 reset ABI:
write `VECTKEY=0x5fa` plus `SYSRESETREQ` to SCB AIRCR at `0xe000ed0c`, bracketed
by data-synchronization barriers, then wait for reset. UM10430 confirms that
SYSRESETREQ triggers LPC18xx peripheral reset. It is not present in this Phase
2 host and must receive its own instruction review in Phase 3.

The secondary executes from SPIFI space. UM10430 documents the SPIFI internal
cache/prefetch and CLIMIT at `0x40003010`; the USB ROM API also exposes a
`cache_flush` callback. This candidate never modifies executing code at runtime:
the image is installed while offline and begins after a reset/boot, when stock
SPIFI initialization establishes the execution mapping. A later live storage
bridge must use a recovered cache/flash API and reset boundary; Phase 2 grants
no runtime-write permission.

## Integrity layers and rollback ledger

The builder updates and verifies, from inside out:

1. inner primary CRC32 at decoded offset `0x08`;
2. inner secondary CRC32 at `0x24`;
3. inner secondary length at `0x28` (`0x1d004` to `0x1d024`);
4. L6IA image-0 element count, decoded CRC32, and payload length;
5. L6IA later-record offsets by serialization (decoded images 1--9 are checked
   byte-identical by SHA-256);
6. TMF zlib data, chunk size/padding, FORM length, HEAD decoded length/MD5, and
   `dinf` decoded length.

The exact machine-readable ledger is
`evidence/derived/firmware/phase2/candidate/changed-byte-ledger.json`. Rollback
restores stock bytes `01 2e 10 d1` at `0x10002a7c`, eight zero bytes at
`0x10000250`, truncates image 0 from `0x34e2c` to `0x34e0c`, restores secondary
length `0x1d004`, and deterministically rebuilds all integrity fields. Restoring
the pinned stock TMF is the independent full rollback.

## What Phase 2 does not claim

- The offline TMF has not been installed and is explicitly marked do-not-install.
- Request `0x69` has not been sent to the TT.
- No read-only protocol, reset command, SD bridge, clean-audio route, sample-rate
  change, Bluetooth feature, or custom audio firmware exists yet.
- Resident boot ROM/U6 storage APIs remain outside this host proof.

Those are later phases. Phase 2 proves the bounded place and control-flow seam
in which Phase 3 can be built without another speculative flash attempt.
