# Phase 10 image-4 normal-mode writer

## Why this replaces RecoveryCode Begin

Element-aware RecoveryCode analysis corrected the old missing-service theory.
The complete updater is supplied in image 1, and command 6 blocks while opening,
writing, or flushing image 4's backing stream before it can return a result.
The static image registry identifies that stream as sector `0x29000`, exactly
the known card image-4 slot at 82 MiB. Repeating command 6 cannot add evidence.

The replacement is a 1,880-byte volatile loader-v2 agent. It uses the same
stock SD read/write calls already live-proven by slot bridge v3, but its ABI
cannot express arbitrary sectors, lengths, payload identities, or versions.
It admits only:

- active image-4 sector `0x29000`;
- proven zero staging sector `0x50000`;
- the fixed 170,184-byte slot envelope / 169,672-byte payload;
- stock 2.61 payload CRC32 `0x62a43bbe`; or
- PBEN-query payload CRC32 `0x364033d3`.

Before any write, the Rust command reads the entire active slot, requires its
stock header, CRC and payload SHA-256, and creates/fsyncs a new backup directory.
The candidate is streamed into staging in sequential 56-byte frames. Firmware
re-reads staging, validates the fixed header and computes the complete payload
CRC. Commit copies payload sectors first and sector zero last. The host then
re-reads all 170,184 active bytes and requires exact equality with the candidate
before stopping the volatile agent.

## Pinned artifacts

- writer: `evidence/derived/firmware/phase10/image4-writer-agent-v1/build5/writer.bin`
- writer SHA-256: `a974be5d91b04c8387d5c7197633c2422d1a72dc4e4d501c8d93cc2900d35820`
- candidate slot SHA-256: `53a45dbff772f23c0095f57b9fde652ee289dcab42084f84adfb96d73b959150`
- expected stock slot SHA-256: `cdb563ba86a3b2c5a97fa4f1c988255e8265854ec51c8256ef081f53619abf52`
- candidate payload SHA-256: `f974dfc81506deee22e6701bf4baa578ec5eb9d35c0ebaaeb26bfccf688ce606`

The ARM image has no relocations and is deterministic across four builds.
Its native test executes bad active binding, sequence rejection, premature
commit rejection, abort, full real-candidate staging, CRC verification, commit,
and byte-exact readback. The release Rust gate passes 124 tests, strict Clippy,
formatting, and release compilation.

## Live gate

Run only after a healthy normal boot with loader state/error/fault zero. The
command requires both exact hashes, an explicit persistent-write flag, and a
new backup directory. After exact commit/readback, physically restart once,
verify LPC 2.61 and ordinary audio, then load the pinned `P8B1` reader and query
PBEN0..3. Keep the stock slot backup until stock restoration has itself passed
exact readback and a normal reboot.

The host workflow is now symmetric for the two admitted states. The install
command accepts only exact stock -> exact PBEN. `restore-sharc-pben-via-agent`
accepts only the pinned stock slot hash and, through the same generic
transaction, requires the live active slot to be the exact PBEN hash. Each
direction creates and fsyncs a new complete pre-write backup, verifies the
staged CRC, commits the header last, and requires complete active readback.
This adds an over-USB rollback path without broadening the agent's two-image
allowlist or sector scope.

The rollback was exercised live after the PBEN observations completed. The
writer admitted the exact active PBEN slot, created and fsynced a new complete
backup at SHA `53a45dbf...9150`, committed the stock payload/header in safe
order, and read back the complete active slot at exact stock SHA
`cdb563ba...abf52`. Loader state/error/fault remained zero and USB audio stayed
present. Post-write normal-boot/audio acceptance remains required because the
running SHARC does not reload from the written slot until reboot.

`tools/run_phase10_stock_sharc_postboot.py` packages that final gate. It
requires an explicit post-write-reboot confirmation and loader generation zero,
loads only exact-hash `P8B1`, and requires all four PBEN-only queries to fail or
expire rather than return the values added by the diagnostic SHARC. It always
tears the reader down, then requires clean loader state plus 48-kHz stereo-duplex
USB enumeration. Three focused tests cover parsing, accepted stock rejection,
and rejection of a surviving PBEN-query success.

The post-write boot gate passed on USB `001:035`. All four selectors completed
with correlated stock error `-3` and zero value, proving the PBEN extension is
absent. Reader teardown left generation 2/state/error/fault zero; 48-kHz
stereo-duplex enumeration and an eight-second simultaneous direct-ALSA
playback/capture stress passed. The user confirmed Bluetooth through the TT
headphones. A read-only query then proved guitar was enabled but stock believed
Amp Out was inserted; the bounded route-main override immediately restored
audible guitar through the same headphones and its exact rollback/retirement
passed. This closes the audible regression while preserving the distinction
between hardware health and the stock Amp/Main branch. Only the final
non-writing Tone+Tap inventory remained for the rollback gate.

That final gate passed at USB `001:036`.  Protocol discovery returned exact
`01 04 04 04`; IDs 0--5 were all healthy stock 2.61, target 4, with types
`[2, 3, 2, 2, 6, 6]`; and command-10 teardown completed.  The non-overwriting
JSON report hashes to `92c4987a24c7fbf0fd08163e3af921edaf1a05ac26f36aab455b55ab9ec958ce`.
No handshake, Begin, command 7, firmware payload, or write was sent.  The
image-4 PBEN-to-stock rollback is therefore complete across physical readback,
normal execution/audio and recovery boot.

`tools/run_phase10_final_recovery_inventory.py` packages the final physical
recovery gate without any firmware transaction.  It refuses to run without an
explicit Tone+Tap confirmation and a new output path, requires the
authoritative `01 04 04 04` protocol response, and accepts only the complete
healthy image-ID set 0--5 at version 2.61, target 4, and types
`[2, 3, 2, 2, 6, 6]`.  Its only stateful operation is the existing inventory
session wrapper, whose unconditional cleanup sends command 10.  It cannot
represent handshake, Begin, command 7, or image data.  Eight focused tests
cover this verifier together with the stock-SHARC postboot verifier.
