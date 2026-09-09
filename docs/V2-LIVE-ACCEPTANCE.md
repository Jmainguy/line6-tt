# Corrected v2 monitor live result — request path retired

> **Superseded safety notice:** Do not run `monitor-self-test` or
> `memory-read`. The first live self-test transfer timed out without returning
> data and left the TT with A+D lit and an unresponsive volume control. A power
> cycle restored ordinary operation and audio. The CLI now refuses both
> commands before opening USB. The register/adapter ABI assumed by v2 is
> disproven; none of the steps below remain authorized.

This runbook minimizes SD-card handling and permits no speculative live read.
It applies only to the already full-write/readback-verified v1 card and the
SHA-pinned corrected-v2 artifacts.

## Immutable identities

- Current v1 slot-0 payload SHA-256:
  `208a01969ee74856fad08db6362c19109773a4af39ca97d58ffbed723b205e6d`
- Corrected v2 TMF SHA-256:
  `dffbadaf5e4350b46bcdaf405aaecc7660c770a575213032ee6881a3c2af8bb1`
- Corrected v2 whole-card SHA-256:
  `ca05d3228ff2f0c689b24455e76191334e05cbe98cddc0a07532ac990de9b0e2`
- Corrected v2 slot-0 payload SHA-256:
  `91a01e20edcc4235b15ce2954670fc9e1dd65ff058d90629545daee719e7c531`

## Fast physical slot update

1. Power the TT off before removing the SD card.
2. Attach the card and freshly resolve the whole removable disk with `lsblk`
   and `udevadm`. It must have size 3,965,190,144 and no mounts.
3. Do not compute another full-card hash and do not invoke the full-card writer.
4. Substitute only the freshly resolved device path below:

```sh
sudo -n env PYTHONPATH=tools python3 tools/patch_custom_card_slot0.py \
  evidence/derived/custom-firmware/v2/tt-custom-usb-read-v2-card.img /dev/RESOLVED \
  --confirm-device /dev/RESOLVED \
  --confirm-v2-card-sha256 ca05d3228ff2f0c689b24455e76191334e05cbe98cddc0a07532ac990de9b0e2 \
  --confirm-current-v1-slot-sha256 208a01969ee74856fad08db6362c19109773a4af39ca97d58ffbed723b205e6d \
  --confirm-patch PATCH-TT-MAINCODE-SLOT0
```

The tool must report version `0x02610000`, exactly 216,588 payload bytes,
217,100 physical bytes written/read back, the exact v1 previous hash, and the
exact v2 final hash. Set the device kernel read-only after `sync`.

## Normal boot before monitor access

Install the card and boot without holding buttons. Require:

- `0e41:5064` at high speed with five interfaces;
- ALSA/PipeWire stereo capture and playback;
- S32_LE, 24 significant bits, fixed 48 kHz;
- one-second capture open/complete;
- normal front-panel behavior.

Do not run `version`; request 1 is the monitor bridge in this image.

## Retired exact v2 self-test

Run only:

```sh
cargo run --quiet -- monitor-self-test \
  --confirm-bridge-sha256 dffbadaf5e4350b46bcdaf405aaecc7660c770a575213032ee6881a3c2af8bb1
```

This was intended to read only 10 bytes at `0x100029fc` and 16 bytes at
`0x10002a8c`. In reality, the first transfer timed out. It must not be retried.

## First resident-code read

No resident-code read is authorized through v2. Static disassembly still
proves `0x1007e8e0` is the resident initializer called by request `0x68` on
2.61, but v2 did not prove a safe way to read it.

The immediate objective remains recovering the resident request-`0x68`/SD
service and replacing repeated physical-card iteration with a bounded USB
installer, now by offline boot-chain and card-image analysis rather than the
retired v2 request.
