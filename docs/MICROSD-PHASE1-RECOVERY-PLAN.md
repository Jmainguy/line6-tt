# AMPLIFi TT microSD Phase 1 recovery plan

## Why this branch is justified

The fully reconstructed Windows UUE path reaches an accepted stock handshake
but its resident Begin operation remains silent. Four supplied TMF generations
prove that the invoked resident code at `0x1007xxxx` is outside every packaged
image. Independent repair reports on Line 6's own support forum identify an
internal removable microSD card as AMPLIFi boot storage and report bit-for-bit
card images booting AMPLIFi 30/75/150/TT hardware.

This is materially different from bypassing silent Begin: it acquires and
restores the device's underlying storage directly, including the resident code
that UUE cannot expose.

Forum reports are leads and independent field evidence, not Line 6 engineering
documentation. All conclusions must be verified against this exact TT before
any write.

## Safety invariants

- Disconnect the 9 V supply and every cable before opening the TT.
- Photograph the complete board and all connectors before touching the card.
- Do not remove or insert the microSD while the TT is powered.
- Do not write, format, repair, mount read-write, or run filesystem checks on
  the original card.
- Prefer a full-size SD adapter with its physical lock tab set. Linux must also
  report the reader block device read-only before acquisition where supported.
- Resolve the exact removable block device by before/after `lsblk`; never use a
  guessed `/dev/sdX` path.
- Preserve two raw acquisitions made after separate reader reconnects.
- Hash each acquisition and require byte-for-byte equality before analysis.
- Work only on copies. Keep the original card bagged and labeled after imaging.
- First restoration test uses a separate replacement card and byte-identical
  stock image. No custom modification precedes two verified stock boots.

## Phase A: board identification

1. Save a powered-off exterior photo and note current USB address/version.
2. Unplug power and all cables.
3. Open only the enclosure; do not disconnect board cables yet.
4. Photograph the entire board at high resolution, then close-ups of:
   - microSD socket/card and glue or retention;
   - every unpopulated header/test-pad group;
   - ARM, SHARC, RAM, SPI flash, and Bluetooth-module markings;
   - board revision/silkscreen labels.
5. Identify the card/socket and removal direction from those photos.

Gate: no card removal until its retention mechanism is visually resolved.

## Phase B: read-only acquisition

1. Capture `lsblk -o NAME,PATH,TYPE,SIZE,MODEL,SERIAL,TRAN,RO,RM,FSTYPE,MOUNTPOINTS`
   before attaching the reader.
2. Insert the original microSD through a locked adapter/reader.
3. Capture `lsblk` again and resolve exactly one new removable disk.
4. Unmount any automounted partitions immediately.
5. Set and verify kernel read-only state when the reader supports it.
6. Record device size, logical/physical sector sizes, model, serial, CID/CSD
   when exposed, partition table, and first/last sector hashes.
7. Acquire raw image A without mounting filesystems.
8. Safely remove and reconnect the reader, repeat identification, then acquire
   raw image B.
9. Require equal byte count, SHA-256, BLAKE2b, and `cmp` result.

Gate: no filesystem parsing or replacement-card write until A and B match.

## Phase C: offline storage analysis

1. Copy the agreed raw image to an immutable evidence path.
2. Parse partition table and filesystem signatures without repair.
3. Map every partition/file/unallocated range and hash each component.
4. Search for the exact supplied decoded image hashes and loader headers.
5. Locate code/data covering `0x1007xxxx` and reconstruct its load mapping.
6. Disassemble the resident request-0x68 service and resolve command 6, command
   11/12 semantics, image slots, integrity metadata, and rollback behavior.
7. Build a byte-identical stock replacement-card image and independently verify
   it against the original acquisition.

## Phase D: stock recovery proof

1. Write only a separate replacement microSD.
2. Use `tools/write_replacement_card.py` with the exact resolved device, image
   SHA-256, and erase phrase. It reads every physical byte back, requires the
   selected image as an exact prefix, and requires a zero tail on a larger card.
3. Install the replacement card, retain the original untouched, and boot.
4. Verify normal boot, version, USB audio, controls, and outputs.
5. Verify Tone+Tap recovery and inventory without Begin.
6. Restore/rewrite the replacement card a second time from the pinned image,
   read it back completely, reinstall, and repeat normal/recovery verification.

Gate: these two complete stock-card installations satisfy the Phase 1 native
or independently verified lower-level install/rollback requirement. Only then
may a custom image be constructed, and the original card remains the physical
rollback anchor.

## Evidence to preserve

- Before/after board photographs and board revision.
- Exact block-device identity and acquisition commands.
- Raw image sizes and SHA-256/BLAKE2b hashes.
- Partition/filesystem manifests and resident-code load map.
- Replacement-card write/readback transcripts and hashes.
- Normal and Tone+Tap USB address, version, inventory, LEDs, and audio state for
  both stock installations.

## External field-evidence references

- Line 6 forum: `SD card image Amplifi 75`, including microSD socket/removal,
  bit-copy restoration, and reported 30/75/150/TT compatibility.
- Line 6 forum: `AMPLIFi TT flash memory/sd card image`, confirming TT-specific
  flash-image identity can change the product exposed to the updater.
- Line 6 forum: a separately linked 512 KiB AMPLIFi 75 SPI dump. Static analysis
  identifies Cortex-M `BOOTCODE`, proving a second resident store on that model;
  it is comparative evidence only and must never be installed on this TT without
  exact hardware and image-equivalence proof.
