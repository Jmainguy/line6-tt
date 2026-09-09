# Bounded U6 page reader candidate

## Revision 4: hardware-state guard (not installed)

Replaces the stale cached-mode byte with one read of SPIFI STAT at 4000301c
under the existing privilege/PRIMASK guard. UM10430 revision 3.1, table 342
(local manual lines 26994 onward) defines VERSION=2 in bits31:24, MCINIT in
bit0, CMD in bit1 and RESET in bit4. The reader requires version exactly 2,
`STAT & 0x13 == 1`, and the same cached 512-KiB capacity. It writes no STAT
bits (including W1C INTRQ), polls nothing, and rejects with zero response
length before flash access if any condition fails.

Important unresolved hardware-description discrepancy: the TT stock backend
polls bit2, whereas this manual labels bits3:2 reserved. No equivalence is
assumed. The candidate admits only the documented revision/state; bit2 alone
does not admit it. Actual TT STAT/version has not been observed yet. A rejected
first request would not establish a device failure and must not trigger retries
or weakening of this predicate. The cached FLS1 software-mode result cannot
resolve the discrepancy.

NXP primary reference: https://community.nxp.com/pwmxy87654/attachments/pwmxy87654/lpc/12589/1/UM10430__LPC18xx%20User%20Manual.pdf
The authoritative detailed table used here is the saved Rev3.1 manual; the
online reference is not used to infer the TT's actual controller revision.

The first two links with the added guard exceeded SRAM and were rejected by
the unchanged linker assertion. This temporary page-dump variant therefore
omits DSP-TX snapshots (0x29), in addition to task/FLS1 snapshots already
disabled. Default and FLS1 builds retain DSP-TX. Audio snapshots, monitor,
SD bridge and rollback remain included; no final-phase capability is dropped.

Current artifact directories: `flash-page-direct-v4-build` and
`flash-page-direct-v4-candidate` under the cache root documented below.
Payload 3252 bytes, 48 bytes headroom. MainCode SHA:
`2acb8038673ea211c495be20ebf42dfa3469e323c0ec457ea1ed008b6817c556`.
TMF SHA: `16d1c3639eb19cb2738e32862239eb8dfe5ce467dfa4c3e703e66a398523ac1e`.
Builder confirms protected regions unchanged. Page and FLS1 linked suites
pass **72 tests in 1.40s**, including active command/reset, wrong version,
missing MCINIT, bit2-only, benign INTRQ, bounds, privilege and mask restoration.
Initial compilation hit /tmp quota; using the existing cache as TMPDIR resolved
it without deleting evidence. No new firmware or command was sent to the TT.

## Revision 3: privilege rejection and exception-path findings

Still offline/not installed. The reader explicitly checks CONTROL.nPRIV
before attempting PRIMASK changes; unprivileged requests return zero actual
length without flash access. Payload 3288 bytes, 12 bytes headroom. Candidate
`flash-page-direct-v3-candidate` MainCode SHA:
`0d8c5516e4210a8fb3e6dbefa5de3678e00b2642a3da58dfb1f5cf502bc9f154`.
Forty-four ARM cases pass (0.82s), including unprivileged rejection and both
inherited masks. Unprivileged special-register readback is not treated as
evidence of the actual privileged mask value in Unicorn.

Stock VTOR installation selects 10008f00. NMI slot 2 targets 100090c0, a
single BX LR. HardFault slot 3 targets 10016994, selects MSP/PSP exception
frame, then branches to 10080094. That handler copies stacked registers,
calls indicator helpers 1000ed54/1000eda4 and ends in a permanent branch to
100800de. Indicator helpers route through 1000e254; its address tables contain
GPIO SET/CLR registers 400f6200..621c and 400f6280..629c. This is a terminal
fault path, not a resumable flash programmer. It is not proof of safe recovery
from a bad flash read. Startup sets CONTROL=2 at 10009100..10009108.
Two byte-pinned evidence tests pass (0.06s).

The review found a separate race that must not be hidden by that conclusion:
stock backend reset writes the controller at 10010a90, then clears cached
mode only at 10010a9c..10010aa2, after waiting. Another task could therefore
be suspended during transition with cached mode still one. Masking this
reader prevents NEW task preemption but cannot cancel a transition already
started. Next correction must check actual controller mapped/command/reset
state or prove callers cannot overlap; the cached byte alone is insufficient.
Do not install revision 3 as though that condition were closed.

## Revision 2: indexed response and interrupt guard

This revision supersedes the 20-byte wire format described historically below.
Command 0x2b now requires **24 bytes**: FRP1, a little-endian 32-bit page index,
and 16 flash bytes. The page ceiling and fixed 512-KiB extent are unchanged.
PRIMASK is saved and interrupts disabled before reading mode/capacity, and
restored on both guard rejection and successful completion. This excludes
ordinary same-core task/interrupt preemption, not NMI/HardFault or autonomous
hardware changes. Privilege and non-maskable-handler review remain necessary
before installation; no mask operation is claimed to prove flash timing.

Two candidate builds compare byte-identical. Under the same cache root, use
`flash-page-direct-v2-build` / `flash-page-direct-v2-candidate` and their
`-repeat-` counterparts:

- MainCode SHA: `8caeb95827cfa7c8ee1fac8d6e3e0765d53e8944a3d20fc0b4b0803edd00f661`
- TMF SHA: `a3e976027410c4dfac101fa9cf0c84a6e71181c1ff3366dbb00df2c715007a7d`
- Payload 3272 bytes, 28 bytes headroom; protected regions unchanged.

The linked page tests execute both inherited PRIMASK states. They assert mask
one on cached mode/capacity and flash reads, and exact restoration on every
return. Page/metadata suites pass **30 tests in 1.49s**.

`src/flash_dump.rs` and the native `flash-dump` command implement sequential
acquisition of exactly 32768 pages, reject short/bad-magic/wrong-index replies,
and stop without retries on transport or decoder failure. Output is created
exclusively before device access. USB acquisition completes in memory before
writing the dump; transport failure leaves an empty reserved output, while
disk-write failure can leave partial data. Only completed disk readback yields
the size/hash success line. A file's mere existence is not successful capture.
The explicit firmware-confirmation flag is an operator guard, not boot proof.
No dump command has been sent. Rust suites pass 60+5+5+5 tests; strict Clippy
passes. Existing firmware remains installed on the TT.

## Revision 1 history

2026-08-31: built offline; **not installed or authorized for installation yet**.
The TT continues running the accepted FLS1 diagnostic.

Command 0x2b, request 0x69 IN, phase 1, exactly 20 response bytes, accepts
page indices 0..32767. FRP1 magic precedes 16 bytes from
`14000000 + page*16`. This covers exactly the cached 512-KiB capacity observed
on the TT, including the boot prefix and proposed third MainCode sector.
No address or read length is supplied by the host beyond this fixed index.

The reader requires cached mode exactly 1 and capacity exactly 524288. On
guard rejection it claims the request with zero actual length and reads no
flash. It never calls the stock flash backend, writes controller registers,
erases, programs, or follows pointers. These scalar guards are not a lock or
proof against a concurrent mode transition; that admission issue remains open.

Static mode evidence: backend reset at 10010a9c sets object+20 to zero;
mapped-mode setup waits for STAT bit 4 at 10010b18..10010b20 and sets the same
field to one at 10010b22..10010b24. Startup's backend is at 10007a40, placing
this byte at 10007a60. Raw bytes are retained in spifi-driver-raw.txt and
checked by the existing pinned backend suite. Do not rerun mode initialization.

Build flags: TT_FLASH_PAGE_EXPERIMENT=1, other experiment flags zero.
Artifacts under `/home/jmainguy/.cache/tt-finish-build.uXpQ9s/`:
`flash-page-direct-v1-build` and `flash-page-direct-v1-candidate`.

- MainCode SHA: `c99b69a33839a5458cd16ce728cbaf8af2dd872c9048a0f372961c0049a9852f`
- TMF SHA: `0dca2bd8fdbfb21dfb865feada2990c12b45f95fe28c44212cf4ed7a254b1c1f`
- Payload 3244 bytes; 56 bytes headroom in the previously used SRAM range.
- Later resident elements, secondary payload and images 1–9 unchanged.

Eleven linked-ARM page-reader cases plus eight existing metadata cases pass.
The page tests observe exact individual flash byte reads at first, proposed
expansion and last pages; reject excessive indices, lengths, modes and
capacities; bound all writes to response/actual-length/stack; verify restored
stack and no controller access. These are isolated execution tests, not live
mapped-flash timing or concurrency acceptance.

Before installation: repeat deterministic build, finish host acquisition with
page-order/full-size validation and exclusive output, verify mode-transition
exclusion for the short copy, and run malformed direction/phase coverage.
Then use the established backup/stage/commit/reboot process. A dump must be
compared against known stock secondary bytes and repeated before interpreting
unfamiliar sectors; erased-looking bytes alone do not establish ownership.
