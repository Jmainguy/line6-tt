# AMPLIFi TT custom-firmware requirements

## Product goal

Turn the Line 6 AMPLIFi TT into a useful, native-Linux computer audio interface
with custom firmware and Rust tooling. Preserve the existing stock-recovery and
USB-editor work as enabling infrastructure, not as the final product boundary.

## MVP: clean guitar interface

The first hardware milestone must provide all of the following:

1. Capture the front guitar/Hi-Z input over USB.
2. Bypass Line 6 amp, cabinet, effect, EQ, dynamics, and ambience processing so
   the captured guitar path is demonstrably clean rather than merely labeled
   "clean" by a preset.
3. Route computer playback and/or the clean guitar signal to the usable
   physical output buses. Stereo connectors are treated as left/right pairs;
   independently controllable buses must not be claimed until measured.
4. Provide low-latency direct/software monitoring controls suitable for JACK or
   PipeWire and a JACK-compatible external effects host.
5. Retain a verified route back to stock firmware and recovery mode.

The clean-path claim requires objective measurements: level sweep, frequency
response, noise floor, THD+N or an explicitly documented substitute, latency,
channel mapping, and a processed-versus-bypass null/comparison test. Listening
alone is not acceptance evidence.

## Expanded interface scope

- Discover and control every physically distinct input and output path exposed
  by the TT hardware, including guitar/Hi-Z, Amp Out, main L/R, S/PDIF L/R, and
  optical output. Connector labels do not prove independent DSP/codec buses.
- Support the sample rates the codec, clocks, DSP, USB descriptors, and S/PDIF
  path can safely sustain. Rate changes must update every dependent clock and
  descriptor; resampling disguised as a hardware-rate change does not count.
- Investigate and repurpose the built-in Bluetooth hardware for useful computer
  operations where the radio/module firmware permits, such as control, MIDI,
  transport, or audio. No unsupported Bluetooth profile will be promised.
- Pursue practical Roland Capture-series-style capabilities supported by the
  hardware: flexible routing/mixing, stereo pairing, per-bus monitoring,
  loopback, mute/dim where feasible, stable low-latency streaming, clock/rate
  control, and persistent settings.

## Engineering and safety requirements

- Keep reproducible reverse-engineering evidence, memory maps, protocol and
  firmware documentation, deterministic build scripts, exact binary diffs,
  tests, and a usable Rust/Linux CLI in this repository.
- Separate observed fact, static inference, and hypothesis in the evidence
  ledger.
- Never write firmware until an unmodified stock image can be installed and
  recovered through the same native path, or an independently verified lower
  level recovery method exists.
- Custom images must be bounded, reproducible, integrity-checked, and retain a
  known-good recovery component wherever the boot architecture allows it.

## Completion evidence

Completion requires live hardware proof of stock recovery, custom-firmware
installation and rollback, clean guitar capture, implemented output routing,
supported sample-rate changes, the selected Bluetooth functions, and every
claimed Capture-style feature. Offline tests alone cannot satisfy these gates.
