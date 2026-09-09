# Phase 1 live stock-card acceptance

This is the exact execution checklist for the two required replacement-card
stock installations. It does not use UUE Begin, command 7, Wine, or Windows.
It writes only a separately identified replacement SD card and preserves the
original TT card plus both acquisitions unchanged.

## Pinned inputs

- Complete TT stock-card image:
  `evidence/derived/card-layout/tt-stock-261-built.img`
- Image size: `3965190144` bytes
- Image SHA-256:
  `d4cb3f79f15269f85c015b2d66a343c05768893e3121e9d9329f8c25f153422b`
- Official L6IA SHA-256:
  `1466963c63840c88d9cd38a53c268bf191704c48dec97d5ae998aa46d02f85cd`
- The complete built image is byte-identical to both separately acquired
  original-card images.

## Preconditions for each write

1. Prefer a separate SD/SDHC card. If no spare exists, the original may be used
   only after explicit user authorization, two matching full acquisitions, and
   a fresh live pre-write hash equal to both acquisitions.
2. The target is at least 3,965,190,144 bytes.
3. Capture `lsblk` before and after attaching the target.
4. Resolve exactly one new whole removable disk. Do not use a partition path.
5. Unmount every automounted child partition.
6. Record device path, by-id path, size, model, serial, disk sequence, and
   logical/physical sector sizes.
7. Confirm the target is not the system NVMe, not the preserved original card,
   and not a USB thumb drive that cannot be installed in the TT.

## Destructive replacement-card write

Substitute the freshly resolved whole-disk path for `/dev/sdX`. The three
confirmations are deliberately redundant:

```sh
sudo python3 tools/write_replacement_card.py \
  evidence/derived/card-layout/tt-stock-261-built.img \
  /dev/sdX \
  --confirm-device /dev/sdX \
  --confirm-image-sha256 \
  d4cb3f79f15269f85c015b2d66a343c05768893e3121e9d9329f8c25f153422b \
  --confirm-erase ERASE-REPLACEMENT-CARD
```

Preserve the complete JSON result. Success proves:

- the exact 3,965,190,144-byte image prefix was written and read back;
- every byte through the physical end of a larger card was read;
- a larger-card tail is entirely zero;
- the reported full-target SHA-256 covers the complete physical target.

Do not use `dd`, a filesystem formatter, or an abbreviated verification in
place of this operation.

## Installation 1: normal boot

1. Disconnect TT power and every cable.
2. Install only the verified replacement card and seat it fully.
3. Reassemble enough of the enclosure to prevent shorts or board movement.
4. Connect USB, then power on normally.
5. Capture:

```sh
date --iso-8601=seconds
lsusb
lsusb -t
sudo target/release/line6-tt info
sudo target/release/line6-tt version
target/release/line6-tt audio-info
```

Required results:

- USB identity `0e41:5064`;
- firmware `2.61`, raw `0x02610000`;
- the expected 48-kHz, 24-bit stereo duplex interface and JACK/PipeWire ports.

Physically verify and record:

- guitar input produces audio;
- USB playback produces audio;
- headphones, Main Out L/R, Amp Out, and the available digital-output test
  setup behave as they did with the original card;
- Tone, Tap, A/B/C/D, master-volume ring, and relevant analog controls respond;
- no unexplained boot loop, mute, noise, or USB disconnect occurs.

## Installation 1: Tone+Tap recovery

1. Power off.
2. Hold Tone and Tap throughout power-on until the recovery indication settles.
3. Record the exact lit buttons and master-volume-ring behavior.
4. Run only the non-Begin recovery checks:

```sh
date --iso-8601=seconds
lsusb
sudo target/release/line6-tt update-protocol
sudo target/release/line6-tt update-device-info
sudo target/release/line6-tt update-inventory
```

Required results:

- protocol raw value `01 04 04 04`;
- product family `10`;
- installed IDs 0--5 all present, target 4, version 2.61, and types
  `[2,3,2,2,6,6]`;
- command-10 session cleanup completes or any observed cleanup behavior is
  recorded exactly.

Do not run `update-handshake`, `stock-begin-probe`,
`stock-zero-chunk-probe`, or `stock-reflash`.

## Installation 2: rewrite and repeat

1. Power off and remove the replacement card.
2. Reconnect that same replacement card to the reader.
3. Re-resolve its current whole-disk identity; never reuse a stale `/dev/sdX`
   assumption.
4. Run the exact destructive replacement-card command again and preserve its
   second complete JSON write/readback result.
5. Reinstall it and repeat every normal-boot and Tone+Tap check above.

The second write is the rollback/reinstall proof: it must start from a physical
card that completed installation 1 and must independently reproduce and verify
the pinned stock bytes.

## Phase 1 completion evidence

Phase 1 is complete only when the evidence directory contains:

- both original-card acquisition hashes and full equality result;
- pinned build output and whole-card equality result;
- replacement-card identities and complete write/readback JSON for writes 1
  and 2;
- normal-boot USB/version/audio transcripts for installations 1 and 2;
- Tone+Tap protocol/device/inventory transcripts for installations 1 and 2;
- physical LED/control/input/output observations for both installations;
- confirmation that the original card remained untouched and available as the
  physical recovery anchor.

Only after every item passes may any custom card image be constructed or
installed.
