# First custom-firmware discriminator

This is the design for the first custom artifact after the Phase 1 stock-install
and rollback gate succeeds. It is deliberately not yet a flashable candidate.

## Purpose

Prove that the native installer can install a minimally changed MainCode image
and that the running device can expose an unambiguous custom-build identity,
without changing audio, USB, recovery, or DSP behavior.

## Required diff

- Start from the SHA-256-pinned official 2.61.00 TMF.
- Preserve archive image records 1 through 9 byte-for-byte. In particular,
  RecoveryCode (image 1) must remain stock.
- Change image 0 only.
- Add the ASCII marker `jmainguy-test-01` only after static analysis proves a
  bounded image-0 location is inert and is not zero-initialized runtime state,
  a table entry, a relocation target, an integrity field, or referenced data.
- Recompute only the integrity fields required by the container/image format.
- Produce a machine-readable byte-diff proving every changed byte belongs to
  the marker or to a required integrity field.

## Version policy

The archive's firmware and compatibility versions are numeric 32-bit fields
(`0x02610000` for 2.61.00); they cannot contain the string `jmainguy`. Keep
those fields at the official values for this discriminator. A human-readable
version string may be changed to `jmainguy-test-01` only if its storage and
display call path are independently identified and the replacement is
same-size or otherwise proven safe.

Until then, the custom identity is the embedded marker plus the artifact's
SHA-256 and external filename. A source-style `# comment` cannot be inserted
into an opaque binary table: it would be ordinary data and could alter runtime
behavior.

## Acceptance gate

Do not construct or transmit this artifact until Phase 1 has demonstrated:

1. one complete, official-equivalent, pinned stock 2.61.00 installation;
2. normal boot and Tone+Tap recovery after that installation; and
3. a second complete stock reflash or rollback.

After those checks, install the discriminator once, verify its identity through
a proven read path, verify audio and USB behavior are unchanged, enter Tone+Tap
recovery, and restore the pinned stock image.
