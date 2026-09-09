# Rust control application

The supported product scope is the live-proven 48-kHz stereo AMPLIFi TT
feature set. Alternate sample rates, extra USB channels, arbitrary per-output
routing, Bluetooth repurposing, and onboard loopback remain research findings,
not product promises.

Two Rust executables provide the same guarded operations:

- `line6-tt` is the scriptable CLI.
- `line6-tt-control` is the native `eframe`/`egui` control panel, following the
  interaction model of the sibling Octa application. `line6-tt gui` launches it.

The GUI keeps USB operations off the render thread and separates Tone,
Library, Audio, Firmware, and Diagnostics. It persists only UI preferences and
paths. It does not persist confirmation checkboxes or silently retry writes.

The volatile interface and librarian modules each own a stock RTOS worker.
Although a worker can retire cleanly, the stock RTOS retains its terminated
task/stack record until reboot. The application therefore refuses to hot-swap
between these two module families. Restore/retire the current module, restart
the TT, then activate the other mode. This is a firmware/RTOS lifetime limit,
not a USB reconnect requirement, and the UI reports it explicitly.

## Product CLI

```sh
line6-tt gui
line6-tt mode-interface
line6-tt mode-library
line6-tt mode-retire
line6-tt tone-list
line6-tt tone-select 0
line6-tt tone-export 0 ./new-export-directory
line6-tt tone-import 0 preset.l6p ./new-operation-directory \
  --confirm-persistent-write
line6-tt tone-apply-patch 0 patch.json ./new-operation-directory \
  --confirm-persistent-write
```

The librarian commands start only the exact pinned v18 volatile agent when the
loader is idle. Imports and patches require a complete live bank backup, a
durable journal, candidate validation, persistent-write confirmation, exact
committed readback, and SHA-256 agreement.

Live tone, clean mode, guitar mute, Master, Amp/Main guitar-route selection,
profiles, JACK/PipeWire, and Ninevolt remain available through their typed CLI
commands and corresponding GUI controls.

## Firmware

Offline validation never accesses USB:

```sh
line6-tt inspect firmware.tmf
sha256sum firmware.tmf
```

Stock recovery flashing accepts only the pinned official 2.61 hash:

```sh
line6-tt --allow-recovery-state-change stock-reflash firmware.tmf \
  --confirm-sha256 0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4
```

Custom recovery flashing requires a SHA matching the selected file plus a
separate risk acknowledgement:

```sh
line6-tt --allow-recovery-state-change custom-reflash modified.tmf \
  --confirm-sha256 EXACT_FILE_SHA256 --confirm-custom-firmware-risk
```

Both flash paths require physical Tone+Tap recovery. Custom flashing validates
the complete ten-record TT archive and every integrity layer, then follows the
official installed-image selection by transmitting only device IDs 0 through
5. Records 6 through 9 are archive resources and are not installed targets on
this TT. A custom image can still prevent normal boot and require restoring the
backed-up microSD card.

## Installation

```sh
cargo build --release
packaging/install-user.sh
```

This installs both binaries in `~/.local/bin` and a desktop launcher under
`~/.local/share/applications`.
