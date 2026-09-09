# Phase 10 v13 worker-stack collision fix

Date: 2026-09-07

## Failure identified

V11 and V12 assigned the persistent worker `0x2000d200..0x2000d800`.
The recovered stock USB-audio layout places the playback OUT descriptor array
at `0x2000d400..0x2000d480` and the capture IN descriptor array at
`0x2000d800..0x2000d880`.  The worker stack therefore overwrote live playback
descriptors.  This explains the intermittent loss of USB playback and the
A+D lockups when the worker first ran; scheduler timing only changed whether
the collision became visible.

## Corrected containment

V13 reserves `0x20003800..0x20004000` as a 2,048-byte descending worker stack.
That interval is the upper tail of the already installed volatile-agent
window `0x20002400..0x20004000`, so it creates no new memory ownership claim.
The linker now rejects any image larger than `0x1400` bytes or any image whose
end crosses `0x20003800`.  The runtime task census rejects every active stock
task interval that intersects the complete reserved stack.

The deterministic v13 image is 4,976 bytes and ends at `0x20003770`, leaving
144 bytes of guard before the stack.  Two independent builds are identical,
contain no relocations, and have SHA-256:

`1969bb44289511fa369ad82f2b4eccf4a9f7ac9073dd8b10fb0e9af504bb4a6e`

Artifact: `evidence/derived/firmware/phase10/interface-agent-v13/interface.bin`.

## Offline gates

- 83 Rust unit tests and three six-test wire-fixture binaries pass.
- strict Clippy passes.
- 18 linked Cortex-M agent tests pass, including exact stack constructor
  arguments and explicit disjointness from both USB descriptor arrays.
- the focused tone/Phase 9/Phase 10 Python selection passes 23 tests.
- the native Phase 10 journal/compensation suite passes.

## Live acceptance

After a healthy normal boot, exact-hash v13 loaded at generation 1 and prepared
worker task 13 without a timeout, USB address change, or fault.  The user
confirmed the left/right USB stimuli sounded correct.  Clean enable completed
at epoch 1 with model 77/ordinal 75 and all ten effect journals live; while it
was active the user confirmed USB tones remained audible and the guitar sounded
clean.  Restore completed at epoch 2, cleared every journal and error, and the
user confirmed the original distorted guitar sound returned.  The former
preparation lockup and USB-playback corruption are therefore absent on v13.
