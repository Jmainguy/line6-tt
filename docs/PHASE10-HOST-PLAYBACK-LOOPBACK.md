# Phase 10 managed host playback loopback

2026-09-08. The Rust client now publishes the TT's USB playback monitor as a
stable stereo PipeWire `Audio/Source` named
`amplifi_tt_playback_capture`. This is host-side PCM loopback: it captures
exactly what the computer sends to the TT playback sink. It is not the
converter's conditional ADC-to-DAC loopback and does not claim to capture
guitar, Bluetooth audio, or the TT's post-DSP physical-output mix.

Commands:

```sh
line6-tt playback-loopback start
line6-tt playback-loopback status
line6-tt playback-loopback stop
```

Start discovers exactly one live TT `Audio/Sink` from structured `pw-dump`
JSON. It runs `pw-loopback` with two channels, `stream.capture.sink=true`, and
an `Audio/Source` playback endpoint. A create-exclusive record in
`XDG_RUNTIME_DIR` contains the PID, Linux process start ticks, exact argv and
sink. Status and stop require all process-identity fields to match; stop
therefore refuses a stale/reused PID. Startup waits for the exact source node,
and stop verifies that the exact managed process exited after SIGTERM.

## Live acceptance

The start/status/stop lifecycle passed on the attached TT. `wpctl` classified
the resulting node as `Audio/Source`; `pw-dump` showed stereo FL/FR source
ports and the input stream bound to the exact TT sink with
`stream.capture.sink=true`.

A 48-kHz, 16-bit, left-only calibrated stimulus was played to the TT sink at
0.10 stream volume while 192,000 frames were captured from the new source and
streamed directly into FFmpeg `astats` (no recording file). Results:

| Channel | Peak | RMS | Samples |
|---|---:|---:|---:|
| Left | -39.991257 dBFS | -46.116893 dBFS | 192,000 |
| Right | digital silence (`-inf`) | digital silence (`-inf`) | 192,000 |

This proves channel-preserving USB-playback capture through the virtual source.
The process remained identity-valid after the measurement, then stop removed
the source cleanly. Unit tests pin unique sink selection and the exact
monitor/source properties; strict Clippy passes.

The installed release SHA-256 is
`12ebe9b217c61d9359fdb0e54d82f7fdacab383b333d00e41f1aabc9f4e74a2f`.
A later non-mutating post-install regression reconfirmed USB `0e41:5064`,
firmware 2.61, ALSA stereo playback/capture, all six TT JACK physical/monitor
ports, and absence of both the managed process record and virtual source. Its
exact record is
`evidence/acquisitions/phase10-20260908-host-loopback-postinstall-regression.txt`.

The official PipeWire loopback documentation defines this virtual-source and
sink-monitor construction:
<https://docs.pipewire.org/page_module_loopback.html>.
