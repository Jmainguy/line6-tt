# Missing original-count gate at the planned reply hook

2026-08-31. Static execution result, not a live malformed-packet experiment.

Stock normalizer `0x10082666` receives an eight-byte reply header, stores its
request ID, treats negative second words as errors, and at `0x10082698`
shifts a nonnegative word count left by two. The 32-bit shift discards the
upper two bits before the capacity comparison.

`tests/test_stock_reply_count_normalization.py` executes these exact pinned
instructions with modeled receive leaves:

| Original count/status | Normalized word | Payload read |
| --- | --- | --- |
| 1 | 4 | 4 bytes |
| 0x40000001 | 4 | 4 bytes |
| 0x40000000 | 0 | None |
| 0 | 0 | None |
| -9 | -9 | None |

Five tests pass, including stack/return and fixed record pointer/capacity
checks. This does not show the DSP produces malformed counts, external input
can reach this path, or a live overflow occurred.

## Consequence for the asynchronous scalar reader

The experimental hook at `0x10082fe8` runs after normalization. Its borrowed
reply parser accepts normalized status 4 with the expected buffer, matching
custom request ID and deadline. Those checks cannot distinguish the first
two cases. The separate raw-wire parser requires success count exactly 1,
but the late hook does not inspect the original header.

Installation must remain disabled until an earlier owned-reply gate validates
the original count. It must recognize reserved custom request IDs, require
success count exactly 1 or the allowed error shape, and preserve stock-ID
behavior. Rejecting a malformed owned frame also needs defined stream
handling: branching past a receive can desynchronize subsequent replies.
Do not insert an unverified early return or globally change stock behavior.

Next inspect the completed eight-byte header path before `0x10082698` and
the framed transport's discard contract. This is a concrete prerequisite for
output/mute reads, not optional USB endpoint lifecycle work. No hook was
linked, installed or invoked on the TT. Parser header comments now state
the missing prerequisite; existing tests are not end-to-end wire validation.

## Early count guard implemented as an offline interception candidate

`tests/reply_count_guard_probe.S` replaces exactly the four bytes at
`0x10082698` (shift and normalized-status store). It saves the raw count,
replays both operations, and checks only the reserved custom-ID range
0x80000000..0xfffffffe. For those IDs, a nonnegative original count other
than 1 changes the normalized status to -41. Crucially r2 retains exactly
the stock shifted byte length: subsequent payload reads/discards take the
same path and request the same amount of data. Low IDs and 0xffffffff
retain stock behavior. Negative wire errors already branch around this site.

This avoids inventing a new stream discard operation: a malformed custom
count that previously aliased a scalar now reaches the late hook as an error
after the same stock consumption. It does not claim to resynchronize any
already-corrupt stream or repair all stock malformed-count handling. If the
stock receive itself fails, the usual failed-receive path still applies.

The isolated linker places the guard at 0x10089a00 for testing only; that
address is NOT an approved free location in the combined reader. Integration
must choose a nonoverlapping location and verify all relevant stock bytes,
global ID ownership, hook ordering and packaged code before installation.
The guard uses eight extra stack bytes and no persistent storage or MMIO.

30 actual-normalizer execution cases pass: five count/status cases, with
and without the guard, for stock ID 42, custom ID 0x80000001, and reserved
ID 0xffffffff. Cases verify return/stack, normalized record fields and payload
read counts. The transport leaves remain modeled; no malformed input was
sent to hardware. Combined firmware placement and live read completion are
still outstanding.

## Combined offline reader integration

`TT_REPLY_COUNT_GUARD=1 bash tools/build_ahb_state_probe.sh --with-ahb-code`
now compiles and links the guard alongside the actual late reply hook. The
flag defaults off and accepts only 0/1. With a reply-hook profile it requires
the AHB-code linker profile; the smaller split-reader profile is rejected.
The normalizer patch is emitted separately as `reply_count_patch.bin`.

In this exact profile the 34-byte guard resolves to `0x10089c84`; the late
reply interception entry is `0x10089c1c`. The complete reader section is
886 bytes at `0x10089930` and fits its enforced bank ceiling. No fixed test
address is reused, and no unresolved symbol remains. These are linker
placement facts, not proof that every proposed RAM region is live-owned.

`tests/test_combined_reply_count_guard.py` builds twice, compares reader,
early/late patch, AHB code and state binaries, verifies the normalizer branch
target from the linked symbol, and executes fifteen stock-normalizer cases
against that actual combined reader section. Together with the isolated
stock/guard tests: **31 pytest tests passed in 11.51 seconds**. One combined
test includes the fifteen internal execution cases.

No archive/envelope was packaged, no live binding was published, and no
firmware installed. Later work must carry this opt-in into the final selected
reader profile, validate its lifetime/admission requirements and prove a
real read completion. Passing this profile does not complete Phase 6.

## Fuller-profile placement correction

The previous second-local-SRAM placement does NOT fit the fuller
`--with-live-diagnostics-reset-lease` profile: it shifts completion code
through 0x10089f11, overlapping the metadata adapter at 0x10089ef0.
The linker correctly rejected this; no overlap assertion was weakened.

The guard section now resides in the main `.payload` region for all AHB
profiles, preserving direct branch reach and leaving second-local completion
and metadata sections in place. The fuller profile successfully links with
guard at **0x10017d70**, size 34 bytes, and late hook at 0x10089c1c.
The build at `/tmp/tt-ahb-state-probe.BRyXSA` completed successfully:

- Main payload SHA256: `bec5b9519dc89681e549b1f3f9b5f66af237b467a097ca3ccce720114744cf36`
- Reader SHA256: `99545cca22351ffd575223b1aeffb6707deea5fd0a282e637cd5327e904b340b`
- AHB state SHA256: `f5aaed0b1588ec301840f02b789f10659f693dbfade7c0b41227ea00d86d3980`

Fifteen guard cases executed successfully from this full-profile payload.
The smaller profile was rebuilt twice at the new placement and its combined
and isolated tests passed again: 31 tests in 11.43 seconds. The full profile
was built once, so this checkpoint does not claim two-build determinism for
that full profile. Temporary build files may disappear at reboot; sources
and the build command above reproduce the work.

This fixes the guard's placement incompatibility only. Existing task fault,
stale-event and cancellation terminal placeholders in the fuller profile
remain unresolved; it is not an installable firmware image or a proven live
read path. No TT command, flash, or reset occurred.
