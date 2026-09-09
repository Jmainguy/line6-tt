# AHB expansion evidence checkpoint

2026-08-31. Candidate interval: 200020a4..20004000, 8028 bytes.
No installation authorization or Phase 6 completion is claimed.

Architecture update: this interval is now evaluated primarily as the volatile
second-stage agent window, not as a home for an ever-growing permanent monitor.
The ownership, instruction-fetch, cache, interrupt, DMA and reset gates below
still apply unchanged. See `PHASE6-VOLATILE-AGENT-PIVOT.md`.

Live result (2026-09-01): the chosen agent window is
`20002400..20004000`. The installed permanent bridge/loader state ends at
`20002300`, leaving a 256-byte separation. Actual uploaded ARM agents execute
from the window and can be stopped and replaced during USB audio. An active
agent is erased/deactivated by normal reboot. This closes the execution-window
ownership and reset-lifetime gate for bounded agent images; it does not make
the excluded upper USB SRAM or the unimplemented address interval usable.

## Established

- Actual acquired TT bootloader: primary extension validates, loads exactly,
  survives early startup and real task construction through first dispatch.
  See PHASE6-TT-BOOTLOADER-MAPPING.md and its composed execution tests.
- Existing inventory tiles 20000000..200020a3 with ten known objects; the
  extension follows one alignment byte. Serial/audio bounds and alias-site
  classifications are retained in PHASE6-ADDITIONAL-MEMORY.md.
- New `test_stock_storage_pool_execution.py` executes actual pool constructor
  10014454, memset, list insertion/removal, exhaustion and return/reallocation.
  Constructor arguments are pinned to instructions/literals at 1000d2c2..dc.
  It yields exactly six 512-byte buffers at 10007ae0+n*512, n=0..5, followed
  by null. Returning a buffer makes only that entry available. Guest writes
  stay in the pool backing, context and bounded test stack; AHB-tail sentinel
  bytes remain unchanged. No constructor/list helper is stubbed.
- Targeted pool, AHB layout, serial and bit-band tests: **8 passed in 0.40s**.

## Evidence boundary and next actions

The pool test covers the traced storage allocator, not every caller's later
use of a pointer. SD DMA bounds and intact pool metadata remain assumptions
of the documented normal path. It is not a live allocation trace.

The installed generic monitor admits its fixed primary/secondary ranges and
architectural health fields; it cannot read the AHB tail or MPU registers.
Do not send an unsupported arbitrary-memory request to infer those values.
A dedicated bounded snapshot is needed for live AHB/MPU agreement. Data-only
relocation can avoid instruction-fetch permission as a prerequisite, but it
does not eliminate ownership or startup requirements and is not the final
all-feature firmware.

Remaining work: integrate the already-proven loader geometry with the current
bridge, resolve runtime-owner assumptions for the exact proposed allocation,
and add a bounded live observation path before approving execution from AHB.
Upper USB SRAM 2000dc00..20010000 remains stock updater scratch, and
20004000..2000c000 remains unimplemented RAM on LPC1820. Neither is fallback
space. No device command, flash operation or SD write occurred in this audit.

## Current bridge baseline integrated into loader tests

The accepted flash-page-v5 decoded MainCode has been preserved at
`evidence/acquisitions/u6-20260831/installed-flash-page-v5-image-00.bin`, SHA256
`cfcf29df4dfe6acf7fccc8a1858d86e51b0d5f0fe49e8ee1553faa839ed16b0d`.
This is a copy of the installed candidate artifact, not a new device read.
Its physical-envelope acceptance evidence is PHASE6-FLASH-PAGE-INSTALL.md
and PHASE6-U6-LIVE-ACQUISITION.md.

The in-memory extension helper now explicitly accepts exactly that hash as
well as pinned stock, rejecting arbitrary input. The byte-preservation and
composed acquired-loader suites run against both baselines. Zero, 1, 268 and
8028-byte extension cases validate, load and reach the stock initial task with
the current bridge still present. Tests check every original byte except the
necessary split/CRC/final-descriptor fields; first/second loaded element bytes,
dispatcher hook and internal-flash secondary bytes remain intact.

**25 tests passed in 10.55s.** This integration is still in-memory and uses
deterministic test payload bytes, not relocated firmware functions/state. It
does not free near SRAM by itself. Next implementation must assign real state
or code, relink references, package the resulting sections, and verify that
image with the same acquired-loader path. No TMF, card or device was updated.

## Real current-bridge state relocation packaged offline

`tools/package_ahb_bridge_probe.py` now composes the accepted v5 baseline,
relinked near code and complete initialized bridge state in memory. It accepts
only the exact v5 baseline, requires an unchanged dispatcher hook and exact
548-byte `TTB3` state initialization, bounds code by the accepted near extent,
and clears stale old near-code/state bytes after the replacement. The third
element grows by 549 bytes including alignment; secondary flash stays exact.

`tests/test_ahb_bridge_package.py` builds the current flash-page bridge twice
from source, first checks each original near payload against the accepted
baseline, then relinks with the existing experimental data-only linker. Both
complete decoded results match. Relinked near code is **2718 bytes**, leaving
**582 bytes** to the local SRAM ceiling (versus 32 currently installed). State
occupies 200020a4..200022c8. All functions remain in local SRAM under this
linker; no AHB instruction fetch is needed for this state-only step.

The exact packaged result runs through the acquired TT stream/validator/loader,
handoff, startup and first task dispatch tests. Loaded state survives that
path. The test also rejects changed hooks and incomplete state, and checks no
unresolved symbols. **One composed build test passed in 2.76s**, including two
fresh builds and existing native monitor/bridge regressions.

This is now real relocated state, not a filler-only image. It is not installed,
and its relocated bridge command execution, peripheral concurrency, enclosing
archive/slot integration and live rollback acceptance remain to verify. The
full Phase 6 feature set is not implemented by this space-making change.

## Relocated bridge command execution

The fresh-build package test now executes `phase6_bridge` at its real linked
symbol address from each packaged result. `tests/ahb_bridge_command_harness.py`
checks initial status, write-before-begin rejection, abort, malformed begin,
idle verify rejection and repeated status/abort. Wire status reports exact
state/error fields and unchanged active/staging LBAs. Status leaves state
byte-identical; final abort restores the initialized `TTB3` plus zero state.

Every guest store is confined to the relocated 548-byte state, bounded output/
actual-length fields or test stack. Surrounding state sentinels survive.
Entering either stock SD transfer is rejected, and MMIO is not mapped. This
demonstrates that the relinked code actually addresses the new state, rather
than merely carrying a section with its bytes. Both independently built
packages pass; combined build/command/startup test **passed in 2.78s**.

Successful stage/verify/commit and their SD buffers are not covered by these
no-I/O cases. Next connect modeled sector I/O to the relocated buffer, exercise
the full update/rollback sequence, and package/check the enclosing archive.
Actual SD/controller concurrency and live recovery remain separate gates.

## Full relocated staging and commit executed with modeled SD

The packaged ARM command harness now stages the complete relocated image over
64-byte commands, runs the real outer/primary/secondary CRC verifier, and
commits through the real bridge copy loop. Only stock SD read/write functions
are replaced by a sector dictionary. Every call requires the relocated buffer
at 200020c8, exactly one sector, and a preallocated active/staging LBA.
No MMIO is mapped and no physical device is accessed.

The model starts with the distinct accepted v5 envelope, then stages the new
relocated envelope. Both envelopes pass the independent slot validator.
All active sectors remain byte-identical during staging and verification;
staging readback equals the complete requested envelope. Verification reaches
state 2/error 0. Commit reaches state 3/error 0 and writes precisely active
payload sectors 1..N-1 followed by active sector 0. Final active bytes equal
the target. The same sequence passes for both independently built packages.

**One full build/command/loader test passed in 42.88s**, executing actual CRC
instructions rather than substituting host CRC answers. This is successful
transaction and relocated-buffer evidence, not SD hardware behavior or
power-loss atomicity. Interrupted/error transfers, reverse update to the
accepted image, surrounding archive preservation and live acceptance remain
to verify. No new image was installed.

## Interrupted commit and reverse update

The ARM SD model now fails the second active payload-sector write. The first
payload sector is already changed; the header and all subsequent active sectors
remain unchanged. The bridge returns verified state/error 6 and stops issuing
writes. Removing the modeled failure and retrying commit completes the exact
target, retaining header-last order.

This explicitly demonstrates a **non-atomic failure window**: keeping the old
header does not keep the old payload intact. Do not claim power-loss rollback
or safe normal boot after an interrupted commit. This retry test retains RAM
state and staged bytes; it is not recovery after a reset or a torn SD write.

After successful commit, the same executing relocated bridge aborts its
transaction state, stages the exact prior accepted v5 envelope, verifies it,
and commits it back with header-last ordering. Active bytes remain unchanged
during reverse staging/verification. Restored used-length bytes exactly match
the original envelope and pass independent inner/outer CRC validation. Any
sectors beyond the shorter restored envelope are outside this equality claim.

The combined deterministic-build, relocated-command, failure/retry, reverse
update and loader/startup test **passed in 43.60s**. The transaction sequence
runs once after proving both package builds identical. No hardware operation
occurred. Enclosing archive preservation and live placement/rollback acceptance
remain open.

## Archive alignment corrected and full TMF round trip checked

The first relocation-only decoded image grew by 549 bytes and was not
four-byte aligned. The L6IA archive requires decoded payload lengths divisible
by four; thus the earlier decoded-only success was not archive compatibility.
The packager now appends three explicit zero bytes inside the extended third
load element after the 548-byte state. Total image growth is **552 bytes**.
State remains 200020a4..200022c8; padding occupies 200022c8..200022cb. No
secondary bytes are appended or changed to satisfy alignment.

`package_archive` accepts the exact pinned stock TMF, replaces only MainCode,
recompresses and reparses it, requires exact decoded MainCode recovery, and
compares every complete subsequent image record (metadata plus payload) against
the original. Both deterministic builds produce identical full TMFs in memory.
The corrected padded image also passes relocated commands, interrupted-commit
retry, reverse update, acquired-loader execution and first-task startup.
**One combined test passed in 45.80s.**

No TMF output was installed or written by this in-memory test. Live AHB-owner
agreement and relocated-state peripheral/DMA behavior remain unverified; a
successful archive round trip does not authorize installation on its own.

## Preserve the currently accepted AHW1 diagnostic

The state-relocation packager now also accepts the exact live-accepted AHW1
baseline SHA4dea73f72484daa60f866cb672e6bef61e2b104105b2f4106ea1f4145ee10abf.
Its artifact copy is `evidence/acquisitions/u6-20260831/installed-ahb-word-image-00.bin`.
The pinned-input allowlist still rejects arbitrary images. The diagnostic
options are explicitly set per test variant, avoiding inherited environment
flags that could silently combine different diagnostics.

Two fresh AHW1 builds reproduce the accepted near payload before relocation;
the independently relinked/padded decoded images and full TMFs then match.
The AHW1 relocation variant passes the complete modeled update, interrupted
commit/retry, reverse update and acquired-TT loader/first-task execution path:
**1 passed, 1 other variant deselected in 41.55s**. The earlier flash-page
variant remains separately covered by its recorded run, not rerun here.

This prevents the proposed relocation from dropping AHW1 in favor of the older
flash-page diagnostic. It remains offline; Bluetooth/control activity has not
yet been reported by the user for the outstanding live memory observation.
No new device command or installation occurred in this step.

## Bluetooth observation and relocated AHW1 command verified

The user subsequently confirmed Bluetooth playback. Two live AHB acquisitions
match the idle, USB playback, capture and duplex baseline exactly; health
remained clean. See PHASE6-AHB-WORD-DIAGNOSTIC.md for hashes and retained dumps.
Bluetooth playback is now an observed condition, not an outstanding request.
Unchanged sequential snapshots still cannot exclude transient/dormant writers.

The packaged ARM command harness now executes AHW1 on relocated firmware in
initial idle state, after a rejected write, after successful modeled commit,
and after reverse commit. It reads indices 0/1/2/8/9/136/137/2006, covering
state magic, transaction fields, sector-buffer boundaries, padding and the
last admitted word. Replies must contain exact magic, echoed index, length
and current RAM bytes. The entire AHB bank stays byte-identical across each
observation sequence, no SD calls occur, and existing write guards remain.

The AHW1 deterministic-build/archive/command/rollback/acquired-loader test
passed: **1 passed, 1 deselected in 43.81s**. This checks the diagnostic on
the actual relinked code, not just the unrelocated firmware. It does not model
asynchronous DMA or prove physical relocated-buffer operation. Relocation
remains uninstalled; Phase 6 remains incomplete.
