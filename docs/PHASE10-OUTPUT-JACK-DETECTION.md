# Phase 10 output jack-detection semantics

Status: **static semantics complete; the four raw Root fields are removed from
the product output-control surface, and the narrower Amp/Main guitar-route
behavior is live-proven.**

The TT 2.61 fields named `MainOutL`, `MainOutR`, `Ampout`, and `Headphone` are
not independent output enables or mutes. They are DSP-visible mirrors of the
physical connector-detect GPIOs. This closes the ambiguity left by the earlier
live pulses.

## Exact stock path

The analysis is pinned to decoded image 0 SHA-256
`3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e`.
`tools/analyze_output_jack_states.py` reproduces the result and rejects any
other image.

The stock poller at `0x1008110c`:

1. polls selectors 0 through 4 through GPIO reader `0x1000ef78`;
2. maintains a shared five-bit state word at `0x10002a04`;
3. emits event class 2 with transition 6 when a GPIO becomes asserted and
   transition 7 when it becomes clear;
4. publishes the event through the registered callback list.

The GPIO table at `0x140100ba` is exactly:

| Selector | GPIO | Published Root property | Bit |
|---:|---|---|---:|
| 0 | P0.14 | not published by this consumer | `0x01` |
| 1 | P0.11 | `Ampout` (`0x39b`) | `0x02` |
| 2 | P1.7 | `MainOutR` (`0x39a`) | `0x04` |
| 3 | P1.11 | `MainOutL` (`0x399`) | `0x08` |
| 4 | P2.4 | `Headphone` (`0x261`) | `0x10` |

The consumer at `0x100859cc` accepts only transitions 6 and 7, rereads the
complete bitmask through `0x10081330`, selects the corresponding bit, and
tail-calls one of four fixed Root-property wrappers. Each wrapper forwards a
typed bit through common setter `0x1008800c`. This is a one-way hardware-state
publication path; it is not a UI output-control implementation.

## Reconciliation with live tests

- Clearing `Headphone` did not mute guitar or USB playback because it only
  falsified the DSP's copy of the jack-present state.
- Forcing `MainOutL` while no main cable was connected changed stereo into a
  duplicated/collapsed presentation because stock routing reacts to connector
  presence, including mono/stereo fanout policy.
- Forcing `MainOutR` or `Ampout` produced no headphone differential in the
  tested topology. The official manual predicts the Ampout consequence at the
  Amp and Main buses, not at headphones, so the Ampout headphone result is not
  evidence against a bounded stock-mode route control.
- The next hardware poll can overwrite a forced value. These fields are not a
  durable or authoritative route configuration.

The raw Rust diagnostic command is therefore named
`agent-interface-override-jack-state` and prints an explicit warning. It is
not used by host profiles or presented as a generic output control. A
simultaneous physical capture subsequently proved the narrower stock behavior:
forcing `Ampout=false` raised Main Left by 39.14 dB and reduced Amp Out by
11.01 dB; exact restore returned Amp Out within 0.55 dB of baseline. The
user-facing alias `agent-interface-route-guitar main|amp` exposes only this
measured split, remains volatile, journals the original mirror value, and must
be restored before agent teardown.

Supported operations now include this bounded guitar-route selection alongside
stereo USB playback, global Master level, selective guitar mute, clean
processing mode, tone/preset control, and bounded JACK monitor routing.
Arbitrary independent per-connector routing still requires a new DSP route
implementation.

## Reproducible evidence

- `evidence/derived/firmware/phase10/output-jack-states-v1.json`, SHA-256
  `5f16a236c44bbd32b34b4560c9350b5d13304cfe989aceec72670177c0bacd02`;
- `output-jack-state-decompile.txt` and
  `output-jack-state-instructions.txt` for the bounded functions;
- `output-jack-bitmask-xrefs.txt` for the state-word writers/readers;
- `output-jack-detect-gpio-table.txt` for the exact ten GPIO-table bytes;
- `tests/test_output_jack_states.py` for hash, mapping, transition, and
  checked-in-result reproducibility.
- `evidence/acquisitions/phase10-20260908-amp-main-route-v2/report.json` for
  the simultaneous live route and exact-restore measurement.

No live USB write, reset, recording, or firmware replacement was used to
recover these semantics.
