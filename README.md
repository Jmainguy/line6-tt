# Line 6 AMPLIFi TT Linux USB control

Evidence-driven investigation of native Linux control for Line 6 AMPLIFi TT
tones, amp models, effects, parameters, and presets (`USB VID:PID 0e41:5064`).
The work is seeded from the Windows Driver2_5 installer, supplied ToneMatch
firmware, an attached TT, and the capture discipline developed in the sibling
Octa project.

The supported product target is the live-proven stereo 24-bit/48-kHz Linux USB
interface: clean Hi-Z guitar, guitar mute, Master level, Amp/Main guitar route,
tone editing, all 100 preset slots, JACK/PipeWire, and Ninevolt integration.
The remaining alternate-rate, extra-channel, arbitrary-routing, onboard
loopback, and Bluetooth-repurposing work is intentionally left as documented
research. Acceptance requirements are defined in
[`docs/CUSTOM-FIRMWARE-REQUIREMENTS.md`](docs/CUSTOM-FIRMWARE-REQUIREMENTS.md).
The ordered implementation and verification program is in
[`docs/USB-DIAGNOSTIC-MONITOR-PLAN.md`](docs/USB-DIAGNOSTIC-MONITOR-PLAN.md).

The project is complete on the accepted no-hardware-modification scope. See
[`docs/PROJECT-COMPLETION.md`](docs/PROJECT-COMPLETION.md) for the delivered
features, authoritative hardware limits, elapsed effort, and publication
boundary. Small reproducible measurements and manifests are published under
[`public-evidence/`](public-evidence/README.md); vendor binaries, firmware
images, PDFs, packet captures, SD-card images, and device backups are excluded.

The corrected custom-route wire format, handshake, command table, and bounded
hardware acceptance sequence are in
[`docs/USB-EDITOR-PROTOCOL.md`](docs/USB-EDITOR-PROTOCOL.md).

The complete structural inventory of official firmware images 0 through 9,
the raw-SD working/state regions, and the separate LPC ROM/U6 boot-flash layer
is in [`docs/FIRMWARE-IMAGES-0-9.md`](docs/FIRMWARE-IMAGES-0-9.md). The supplied
archives contain ten image records; there is no image 10.

The replacement for the failed request-1 experiment is the storage-aware
[`USB slot bridge v3`](docs/USB-SLOT-BRIDGE-V3.md). Its offline codec and
fail-closed staging/commit model are implemented in
`tools/slot_bridge_v3.py`; firmware installation remains gated on Phase 1 and
recovery of the resident SD read/write/flush ABI.

## Native Rust tool

The project now includes both a scriptable Rust CLI and a native Rust
`eframe`/`egui` application modeled after the sibling Octa control panel:

```sh
cargo build --release
target/release/line6-tt gui
target/release/line6-tt tone-list
target/release/line6-tt tone-select 0
target/release/line6-tt tone-export 0 ./tone-0
```

Preset import/patch and stock/custom firmware flashing are available in both
interfaces with backups, journals, exact hashes, integrity validation, and
explicit write/risk gates. See
[`docs/RUST-CONTROL-APPLICATION.md`](docs/RUST-CONTROL-APPLICATION.md).

The repository now builds a native Linux USB utility; Wine and the Line 6
Windows driver are not required. Most commands are read-only; the one explicit
stock-recovery command is separately SHA-gated:

```sh
cargo build --release
sudo target/release/line6-tt info
sudo target/release/line6-tt version
sudo target/release/line6-tt update-status
sudo target/release/line6-tt update-protocol
sudo target/release/line6-tt update-device-info
sudo target/release/line6-tt update-image-info 0
# After the USB editor-route firmware is installed:
sudo target/release/line6-tt editor-version
sudo target/release/line6-tt editor-slots
sudo target/release/line6-tt editor-current-model 0xSLOT_ID
sudo target/release/line6-tt editor-get-param 0xSLOT_ID 0xPARAMETER_ID
# Writes require --confirm-write. This command preserves the original type tag,
# verifies the change, then restores and verifies the original value:
sudo target/release/line6-tt editor-change-restore \
  0xSLOT_ID 0xPARAMETER_ID 0xNEW_VALUE_BITS --confirm-write
target/release/line6-tt audio-info
target/release/line6-tt inspect evidence/incoming/ToneMatchDesktop_v2_61_00.tmf
target/release/line6-tt plan-update evidence/incoming/ToneMatchDesktop_v2_61_00.tmf
```

With the exact Phase 10 v13 volatile agent loaded and prepared, the measured
stock guitar split can be selected over USB and then restored exactly:

```sh
target/release/line6-tt agent-interface-route-guitar main --confirm-volatile-write
target/release/line6-tt agent-interface-restore --confirm-volatile-write
```

Use `amp` instead of `main` for the documented Amp-Out branch. This is not an
arbitrary output matrix: it controls only the stock Amp/Main guitar split and
must be restored before retiring or stopping the volatile agent.

The recovery-writing diagnostics below are retained for reproducibility but
must not be run on the attached TT. They are historical commands, not current
instructions. `stock-begin-probe` accepts only the pinned stock TMF and cannot
construct an image chunk:

```sh
sudo target/release/line6-tt stock-begin-probe \
  --allow-recovery-state-change \
  evidence/incoming/ToneMatchDesktop_v2_61_00.tmf \
  --confirm-sha256 0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4
```

To distinguish a suppressed Begin reply from a rejected Begin without carrying
firmware bytes, `stock-zero-chunk-probe` sends a 20-byte command-7 header whose
sequence, checksums, element count, and payload are all zero, then aborts:

```sh
sudo target/release/line6-tt stock-zero-chunk-probe \
  --allow-recovery-state-change \
  evidence/incoming/ToneMatchDesktop_v2_61_00.tmf \
  --confirm-sha256 0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4
```

The official Windows control layer retries an empty Begin response for roughly
60 seconds (3,000 attempts separated by 20 ms). A fresh native session waited
65 seconds and still received no reply; its following zero-element OUT stalled.
That disproves the timeout hypothesis. No further live recovery probes should
run until static analysis identifies the missing stock state transition.

## USB audio and Ninevolt

Stock firmware exposes one 48 kHz, 24-bit stereo capture stream and one stereo
playback stream. The official Windows ASIO driver likewise names only two
inputs and two outputs. Amp Out, Main Out L/R, headphones, and optical S/PDIF
may be routed differently inside the TT, but the stock USB interface cannot
address them as separate host channels. Linux does not need the Line 6 Windows
driver for the existing stereo audio path.

Select PipeWire's analog duplex profile (the profile name persists):

```sh
pactl set-card-profile alsa_card.usb-Line_6_AMPLIFi_TT_0-02 \
  output:analog-stereo+input:analog-stereo
```

Run Ninevolt's clean TT profile in one terminal, then pair its mono result to
both sides of the TT output bus in another:

```sh
cd /home/jmainguy/Github/ninevoltnine/ninevolt
cargo run --release --bin ninevolt -- run amplifi-tt-clean

cd /home/jmainguy/Github/jmainguy/line6-tt
target/release/line6-tt route-ninevolt
```

If the guitar appears on the right capture channel, use
`route-ninevolt --capture FR`. `audio-info` prints the exact live JACK port
names and the fixed stock topology. The clean profile contains no amp or effect
model; Ninevolt adds only its pass-through tuner and unity-volume endpoints.

To expose computer playback sent to the TT as a stereo recording source, use
the managed PipeWire loopback. This creates
`amplifi_tt_playback_capture`; it does not include guitar or Bluetooth audio:

```sh
line6-tt playback-loopback start
line6-tt playback-loopback status
line6-tt playback-loopback stop
```

The lifecycle record is kept in `XDG_RUNTIME_DIR`; status and stop validate the
PID, Linux start time and exact command before acting.

The remaining hardware question is the firmware's USB capture tap. If a live
guitar A/B test shows that it is post-DSP, select the firmware's `No Amp` model
and disable every effect block before capturing. A custom firmware patch is
only needed if that setting still colors the USB capture stream.

On the attached TT these report USB identity `0e41:5064`, ToneMatch firmware
`2.61`, UUE protocol `1/4/4/4`, recovery product family `10`, capabilities
`1=false,2=false,3=true`, installed image descriptors, an idle zero-byte update
channel, and a valid 711,670-byte TMF with a
3,034,144-byte `L6IA` containing ten CRC-valid images. To run without `sudo`,
install `70-line6-tt.rules` under `/etc/udev/rules.d/`, reload udev rules, and
reconnect the TT.

`stock-reflash` accepts only the exact
pinned stock 2.61 TMF and requires its full SHA-256 again via
`--confirm-sha256`. It verifies recovery product, protocol, installed version,
image type, and target; uses the device-returned chunk limit; segments every
USB control transfer to 64 bytes; validates every reply; and attempts command
8 abort if a begun transfer fails. It has not yet been exercised on hardware,
`custom-reflash` separately requires the exact selected-file SHA-256, a custom
risk acknowledgement, complete TMF/L6IA/inner-image validation, and the same
official image-0-through-5 selection used by the Windows updater.

`memory-read` was the client for the experimental custom read-only bridge.
Bridge v1 discarded `wValue`. Corrected v2 then timed out and left the unit in
an A+D/dead-volume state until reboot. Both `memory-read` and
`monitor-self-test` now fail closed before opening USB. Because the v2 card may
still have been installed, every other CLI path to request 1 was temporarily
disabled as well. The second full-card restoration and physical reread later
proved exact stock SHA-256 `d4cb3f79...3422b`, so the ordinary stock `version`
query is enabled again. The retired experimental monitor commands remain
permanently disabled.

## Safety and evidence rules

- Files under `evidence/incoming/` are immutable copies of the supplied inputs.
- All transformations go under `evidence/derived/` and must be reproducible.
- Findings and hypotheses are kept distinct in `docs/EVIDENCE-LEDGER.md`.
- Flash only from Tone+Tap recovery mode after the non-erasing compatibility
  handshake succeeds. Prove an exact stock reflash before permitting a custom
  image in the write-capable path.

- The attached TT is hands-off during the current static-analysis phase: do
  not run `update-handshake`, `stock-begin-probe`, `stock-zero-chunk-probe`, or
  `stock-reflash`, and do not request a power cycle merely to try another
  hypothesis.

- Every command that enters, prepares, aborts, or writes an update session now
  also refuses to run unless `--allow-recovery-state-change` is supplied. This
  is independent of the stock-image SHA-256 and parameter-write gates.

`stock-begin-probe` can enter the device's prepared-update state but contains
no command-7 construction or payload parameter. It is the preferred diagnostic
for resolving Begin because even a successful probe immediately sends command
8 abort instead of continuing into image transfer.

Before running any flash-capable command, `update-protocol` must return
`01 04 04 04`. A normal version response alone does not prove recovery mode:
after one reset the device still returned version 2.61 while request `0x68`
was completely silent. Re-enter recovery by holding Tone and Tap throughout
power-on until the recovery lights remain on.

## Current inputs

| Artifact | SHA-256 |
|---|---|
| `Line 6 Driver2_5 AMPLIFi v2.00.0.0 Installer.exe` | `1c5241bed383dd969abde0943905a20f0c80c3bf3b73d125d267847bfc64368d` |
| `ToneMatchDesktop_v2_61_00.tmf` | `0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4` |
| `defaultSymbolTable_TT.bin` | `4383c924a7b43e4017585c525312b06d6315984122751632c63a6ce502d13fae` |
| `Line 6 Updater v1.28 Installer.exe` | `13245d8201cf2fdf356ede2de90e79c74d2e1a0e33d6185a11bf8b77c12fd54d` |

The installer is a 32-bit NSIS package. Its INF identifies AMPLIFi TT as
`USB\VID_0E41&PID_5064` and installs a 64-bit Windows kernel driver plus an
AVStream filter, control panel, ASIO/interposer components, and support DLLs.
The `.tmf` file is an IFF-like `FORM/L6FF` container whose `data` chunk begins
with a zlib stream. Decompression produces a 3,034,144-byte `L6IA` archive.
Its ten image records, byte order, bounds, and CRC-32 checks are now decoded.
Images 0–3 contain ARM Thumb firmware; the main pair includes the USB stack and
the `ToneMatchMain` / `ToneMatchDesktopMain` task metadata.

On the attached TT, Linux USB Audio Class 2 support already provides stereo
24-bit playback and capture. Two additional unbound vendor interfaces are the
likely editor/update transports:

| Interface | Class | Endpoints | Current Linux binding |
|---:|---|---|---|
| 0 | vendor-specific | bulk OUT `0x01`, bulk IN `0x81`, 512 bytes | unbound |
| 1 | vendor-specific | bulk OUT `0x02`, bulk IN `0x82`, 512 bytes | unbound |
| 2–4 | USB Audio 2.0 | control and stereo isochronous audio | `snd-usb-audio` |

## Reproduce the initial inventory

```sh
sha256sum evidence/incoming/*
7z l -slt 'evidence/incoming/Line 6 Driver2_5 AMPLIFi v2.00.0.0 Installer.exe'
mkdir -p evidence/derived/driver
7z x -y -oevidence/derived/driver 'evidence/incoming/Line 6 Driver2_5 AMPLIFi v2.00.0.0 Installer.exe'
find evidence/derived/driver -type f -print0 | sort -z | xargs -0 sha256sum > evidence/derived/driver-sha256.txt
python3 tools/tmf_inventory.py evidence/incoming/ToneMatchDesktop_v2_61_00.tmf evidence/derived/tmf
python3 tools/l6ia_inventory.py evidence/derived/tmf/data-zlib-unpacked.bin evidence/derived/l6ia
```

## Result so far

The attached unit's USB descriptors and official documentation expose USB as
an Audio Class 2 interface plus a proprietary firmware-updater path. The
Android editor contains no Android USB transport: it opens Bluetooth RFCOMM
SPP UUID `00001101-0000-1000-8000-00805f9b34fb`, then carries the editor RPC
over Line 6 robust-serial, router, and reliable-stream layers.

Static analysis recovered the editor protocol itself, but two conservative USB
experiments found no bridge to it: the Bluetooth stream-open frame, both raw
and robust-serial-wrapped, produced no reply on the vendor bulk pipes. The
wrapped form also caused device-side OUT backpressure until a physical power
cycle. Do not repeat those probes.

The Windows driver's `IM_USB_CONTROL_PACKET` (`0x207`) has also been decoded.
It is a generic wrapper for a standard eight-byte USB setup packet—not an
editor-session activation command. Those bulk experiments do not rule out the
separate USB control-endpoint message port now recovered from the official
updater. The active workstream is testing that stock path first, with a
user-authorized custom-firmware bridge as the fallback: route the already-
present ToneMatch editor service through USB while leaving audio and DSP
behavior untouched.

No modified image has been written. The archive has multiple independent
integrity layers, and stock recovery must be proven first. The TT has a
documented update boot mode (hold Tone and Tap while powering on), providing a
credible recovery path whose remaining proof obligation is a stock reflash and
successful return to both normal and recovery modes.

An offline first-stage custom TMF now exists at
`evidence/derived/custom-firmware/ToneMatchDesktop_v2_61_00_usb_read.tmf`.
It changes one exact 16-byte block in image 0, uses no code cave, enables no
writes, and validates through the inner firmware CRC, L6IA image CRC, TMF MD5,
and container bounds. Its SHA-256 is
`c1326453b1545004873ff1c4e2d3f492444b01b88982f90dcedf941b26a8acf1`.
It has not been flashed; stock recovery and the write transaction remain the
next safety gate.

A smaller candidate editor-route image now exists at
`evidence/derived/custom-firmware/editor-route/ToneMatchDesktop_v2_61_00_usb_editor.tmf`
(SHA-256 `9833f5ed3bc7c68ea7587c7a6e4d720ea30a0da48eca138ca8799c7a5788b3ab`).
The corrected split-image analysis found adjacent candidate stream handlers:
editor RPC at `0x140109dc` and updater RPC at `0x14010dec`. This image changes
the updater thunk's 32-bit target at runtime `0x10017544` to the editor target,
plus the required CRC fields. Images 1–5, including the separate recovery
image, are byte-identical to stock. The decoded diff is recorded under the
same directory. It has not been flashed.

Static analysis of official Updater 1.28 identified the AMPLIFi recovery
transport precisely: USB vendor/device request `0x68`, `wValue=0`, `wIndex=0`,
with reads (`bmRequestType=0xc0`) and writes (`0x40`) split into at most 64-byte
chunks. A complete read-only protocol/device/image-info session succeeded
against this TT in Tone+Tap recovery mode and the device stayed enumerated.
The recovery image table exposes IDs 0 through 5; image 0 reports main-code
firmware 2.61 for device target 4. The updater parses the same `FORM/L6FF` archive and
hands its single image to `L6AmplifiUsbControlPortUpdateEngine`; no modified
image has been sent.

The native `update-handshake` command now reproduces the official preflight
order and is hard-gated to the exact stock 2.61 TMF SHA-256. Its compatibility
handshake is 36 bytes: five recovered image words, one zero-valued element,
and an empty optional-parameter map. It does not issue begin, chunk, end, or
flash commands.

`plan-update` builds the complete image-0 chunk stream offline. It includes
the required 512-byte device-image header, computes the recovered two-word
Fletcher checksum per chunk, and reports the exact element/chunk/wire sizes
without opening the USB device. Both stock and custom images currently plan
to 54,275 four-byte elements; the live device's handshake determines the
actual maximum elements per transaction.

The corrected compatibility handshake has now succeeded on this TT. It
reported a maximum of 1,024 four-byte elements per chunk and 10/5/5-second
begin/write/end timeouts. A prepared handshake is single-use: issuing another
preflight instead of begin latched the parser, so hardware runs must call the
integrated `stock-reflash` path directly after a clean recovery boot.

That integrated path has since been exercised twice, including after a
confirmed four-light Tone+Tap boot. In both runs the device accepted the stock
handshake, accepted the USB control transfer carrying BeginUpdate, but returned
no `DeviceResult` within the initially implemented advertised 10-second
timeout. The first zero-element probe then reached a pipe stall when it tried
its header, consistent with Begin still holding the recovery parser busy. No
firmware image bytes have ever been sent. Static analysis subsequently found
the official transport's approximately 60-second empty-read retry envelope;
the native updater now uses a conservative 65-second Begin window.

The repository now includes an experimental Wine kernel shim and Interposer compatibility
harness. It compensates for Wine's stubbed USB-parent lookup and named callback
interface handling without desktop or mouse automation. The official Interposer
discovers the attached TT and opens its pipe; the updater then issues its first
real device request. The shim forwards that read-only `0x207` USB-control
wrapper to WineUSB and returns the live ToneMatch 2.61 response in the official
12-byte message envelope. Build the complete harness with:

```sh
tools/build_wine_harness.sh
```

The captured open sequence is `0x8000200c` (capability size), `0x80002004`
(capabilities), callback dequeue `0x80002008`, backend registration message
`0x253`, then `0x207` containing setup packet `c0 01 0000 0000 0400`. The live
response is a 16-byte message ending `00 00 61 02`. Write-direction `0x207`
forwarding is intentionally disabled, so this harness cannot send update
chunks while it is being used to establish the official transaction trace.

## Recovered editor primitives

- robust-serial CRC-16/CCITT-FALSE packet framing;
- message-router and reliable-stream headers;
- editor service endpoint `0x03ef` and initial stream-open frame;
- editor request envelope `[command_id:u32le][input_message_type=1:u32le][body]`;
- editor response envelope `[output_message_type=1:u32le][body_length:u32le][body]`;
- read commands for version, symbol table, addressable DSP slots, current
  models, and model parameters;
- typed parameter writes using the recovered command-10 layout, with an
  explicit write gate and an automatic change/readback/restore/readback mode;
- a CRC-checked, synchronously written restore journal retained across process
  crashes or USB disconnects until restoration is verified, plus the
  `editor-restore-journal --confirm-write` recovery command;
- a read-only `editor-snapshot` command that captures firmware/editor versions
  and every addressable DSP slot's current model in one handshaken session;
- TT symbol table with 629 CRC-checked model/parameter/slot names.

The Python modules are deliberately transport-neutral:

```sh
python3 -m unittest discover -v
python3 tools/amplifi_usb.py info
sudo python3 tools/amplifi_usb.py update-status
python3 tools/amplifi_symbols.py evidence/incoming/defaultSymbolTable_TT.bin Amp
```

`tools/amplifi_usb.py editor-open` defaults to a dry run. Its `--send` mode is
retained only to reproduce the documented negative experiment and should not
be used during ordinary development.

See `docs/USB-EDITOR-ROADMAP.md` for evidence gates and the proposed client.
