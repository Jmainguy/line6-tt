# Line 6 AMPLIFi TT control for Linux

A native Linux desktop application and command-line tool for controlling a
Line 6 AMPLIFi TT over USB.

Use it to manage tones, edit amp and effect settings, control supported audio
behavior, and safely inspect or recover firmware without the discontinued
mobile workflow or a Windows installation.

## What you can do

- Browse and select all 100 tones stored on the TT.
- Keep an unlimited tone library on your computer.
- Edit amps, cabinets, microphones, effects, and their known parameters.
- Audition changes live while playing.
- Import official `.l6p` presets and export device tones.
- Back up the complete tone bank before replacing a preset.
- Select clean guitar, mute guitar independently, change Master level, and
  choose the supported Amp/Main guitar route.
- Route audio through JACK or PipeWire and an external effects host.
- Identify the installed firmware as stock or custom and read its version.
- Inspect, restore, or flash validated firmware through guarded workflows.
- Search and download tones from the Line 6 cloud service.

The supported audio interface is stereo, 24-bit, 48 kHz. See
[Hardware limits](#hardware-limits) for the features the TT cannot provide
without circuit-board changes.

## Install

You need a Linux system, a Rust toolchain, libusb development files, and the
usual native GUI build dependencies.

```sh
git clone https://github.com/Jmainguy/line6-tt.git
cd line6-tt
cargo build --release
./packaging/install-user.sh
```

The installer places:

- `line6-tt` and `line6-tt-control` in `~/.local/bin`;
- a desktop launcher in `~/.local/share/applications`.

To let your regular user access the TT without `sudo`, install the included
udev rule and reconnect the device:

```sh
sudo install -m 0644 70-line6-tt.rules /etc/udev/rules.d/70-line6-tt.rules
sudo udevadm control --reload-rules
sudo udevadm trigger
```

## Start the application

Connect and power on the TT normally, then launch **Line 6 AMPLIFi TT Control**
from the desktop menu or run:

```sh
line6-tt gui
```

The application is organized around the work you are likely to do:

- **My Sound** controls the current tone and listening behavior.
- **Tone Library** shows the onboard bank and your computer library.
- **Tone Designer** edits and auditions a sound.
- **Line 6 Cloud** searches and downloads community tones.
- **Audio Routing** manages supported TT, JACK, PipeWire, and effects-host routes.
- **Firmware** identifies the installed build and provides guarded recovery
  tools.
- **Device Health** shows connection and diagnostic information.

Persistent operations never run silently. Tone replacement first captures a
complete bank backup and recovery journal. Firmware writes require separate,
explicit confirmations tied to the selected file.

## Common CLI tasks

The CLI exposes the same guarded operations for scripts and terminal use:

```sh
# Inspect the connected device
line6-tt info
line6-tt version
line6-tt audio-info

# Work with the onboard tone bank
line6-tt tone-list
line6-tt tone-select 0
line6-tt tone-export 0 ./tone-0

# Import an official preset after creating a verified bank backup
line6-tt tone-import 0 preset.l6p ./operation-directory \
  --confirm-persistent-write

# Capture computer playback sent to the TT
line6-tt playback-loopback start
line6-tt playback-loopback status
line6-tt playback-loopback stop
```

Run `line6-tt --help` or `line6-tt <command> --help` for the complete command
reference and safety requirements.

## Audio and external effects

Stock USB audio provides one stereo playback stream and one stereo capture
stream. On PipeWire, select the analog duplex profile:

```sh
pactl set-card-profile alsa_card.usb-Line_6_AMPLIFi_TT_0-02 \
  output:analog-stereo+input:analog-stereo
```

To process the guitar with a JACK-compatible effects host, start a client with
one `:in` port and one `:out` port, then connect it to the TT output bus:

```sh
line6-tt route-external-processor --client effect-host
```

Use `--capture FR` when the guitar appears on the right capture channel and
`--client` when your JACK client has another name. `line6-tt audio-info`
prints the live port names seen on the current machine.

## Firmware and recovery

You must supply firmware obtained for your own device. This repository does
not contain Line 6 firmware, installers, device backups, or SD-card images.

Inspecting an image is offline and does not touch the TT:

```sh
line6-tt inspect firmware.tmf
sha256sum firmware.tmf
```

Firmware flashing is an expert recovery feature. It validates the container,
inner images, device family, version metadata, integrity fields, and exact
selected-file hash before sending data. Stock and custom workflows use
different acknowledgements. Both require the TT's physical Tone+Tap recovery
mode and can leave a failed unit needing SD-card restoration.

Read [Rust control application](docs/RUST-CONTROL-APPLICATION.md) before using
the flash commands. The GUI presents the same checks with plain-language
explanations.

## Hardware limits

The completed, measured feature set is stereo 24-bit/48-kHz USB audio. The
following are unavailable because of the TT board design:

- 96 kHz and 192 kHz converter operation without hardware modification;
- additional independent USB input or output pairs;
- an arbitrary routing matrix for every physical output;
- repurposing the onboard Bluetooth radio as a general computer interface.

The converters are strapped for their stock clock mode, and the USB-facing
audio link is one stereo I2S pair. The application keeps unsupported choices
unavailable instead of advertising modes the complete signal chain cannot
deliver. Existing Amp/Main routing, headphone playback, analog outputs, and
S/PDIF behavior remain usable within the stock topology.

## Safety

- Back up the tone bank before persistent preset changes.
- Keep a verified copy of the original microSD card image before experimenting
  with custom firmware.
- Do not disconnect power during a firmware transfer.
- Treat recovery and diagnostic commands as expert tools.
- Read each confirmation carefully; confirmations are intentionally specific
  to an operation and file hash.

## Documentation

The README is the product entry point. Detailed reverse-engineering records
are kept separately:

- [Evidence-driven firmware reverse-engineering skill](skills/evidence-driven-firmware-re/SKILL.md):
  reusable investigation, hardware-testing, recovery, and publication rules
  developed through this project.
- [Project completion](docs/PROJECT-COMPLETION.md): delivered scope, measured
  results, and final boundaries.
- [Rust control application](docs/RUST-CONTROL-APPLICATION.md): complete GUI,
  CLI, librarian, and flashing behavior.
- [Linux USB librarian](docs/LINUX-USB-LIBRARIAN.md): tone-bank and preset
  workflows.
- [USB editor protocol](docs/USB-EDITOR-PROTOCOL.md): recovered framing,
  handshake, and command model.
- [Firmware images 0–9](docs/FIRMWARE-IMAGES-0-9.md): boot and storage layout.
- [Hardware map](docs/PHASE6-HARDWARE-MAP.md): processors, memory, transports,
  and DSP findings.
- [Requirements audit](docs/PHASE10-REQUIREMENTS-AUDIT.md): feature-by-feature
  acceptance and hardware limits.
- [Evidence ledger](docs/EVIDENCE-LEDGER.md): chronological findings,
  hypotheses, experiments, and corrections.
- [Curated public evidence](public-evidence/README.md): small measurement and
  manifest artifacts suitable for redistribution.

The full story of the project is also available in
[Reverse Engineering the Line 6 AMPLIFi TT for Linux](https://jmainguy.com/logbook/reverse-engineering-line6-amplifi-tt/).

## Development

```sh
cargo fmt --check
RUST_MIN_STACK=16777216 cargo clippy --all-targets -- -D warnings
RUST_MIN_STACK=16777216 cargo test --all-targets
```

The Rust suite is self-contained. Some historical Python research tests need
lawfully obtained firmware, manuals, generated binaries, or raw captures that
are intentionally absent from the public repository.

## License

The original code in this repository is licensed under the [MIT License](LICENSE).
Line 6, AMPLIFi, and related product names are trademarks of their respective
owners. This is an independent interoperability project and is not affiliated
with or endorsed by Line 6 or Yamaha Guitar Group.
