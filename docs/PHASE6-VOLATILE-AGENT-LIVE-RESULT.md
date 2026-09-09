# Phase 6 volatile-agent live result

Date: 2026-09-01

## Installed permanent platform

The corrected agent-loader candidate is installed and booted in normal mode.
The physical active-envelope readback SHA-256 is
`f23f325390073818de78fc3b2e1022695176d4c4de766c2ffd720a09431f0126`.
The decoded MainCode SHA-256 is
`65f5159fd1c2fe060cc1b58a01a9896317f6348911074858dc141bbb7ab76fff`.

The installed platform retains the previously proven USB-to-SD update bridge
and adds only the fixed-window loader:

- permanent code: 2,216 bytes at `0x1001731c`, with 1,084 bytes remaining;
- bridge plus loader state: 604 bytes at `0x200020a4..0x20002300`;
- guard/padding: `0x20002300..0x20002400` remains outside agent uploads;
- agent window: exactly `0x20002400..0x20004000` (7,168 bytes);
- loader state ABI: 56 bytes;
- upload chunk: at most 64 bytes;
- entry: exactly window base plus 32, Thumb only.

The loader admits no host-supplied destination or entry address. It validates
magic, ABI, exact length, reserved fields and CRC32 before activation. The Rust
host additionally requires an exact SHA-256 confirmation. Arbitrary MMIO,
flash and SD writes are absent from the agent-loader ABI. The update bridge is
a distinct retained recovery facility, not an agent command.

## Offline evidence

- Independent permanent builds and archives are byte-identical.
- The acquired TT stream validator, loader, handoff, startup and first-task
  execution pass with the exact packaged image.
- The retained update bridge still passes modeled staging, validation, commit
  and physical-envelope behavior.
- Actual ARM execution uploads the no-op agent and branches to its fixed Thumb
  entry in AHB SRAM.
- Actual ARM execution also uploads and runs the 492-byte discovery agent with
  fixed SRAM/MMIO fixtures.
- `pytest -q tests/test_phase6_agent_loader_arm.py
  tests/test_phase6_agent_candidate.py`: 4 tests passed (the package/startup
  test includes the long acquired-loader execution).
- Rust agent tests and strict Clippy pass.

## Live lifecycle evidence

The initial build identified correctly but stalled the first OUT transfer
before writing agent RAM. This exposed an exact lifecycle error: the callback
must claim an OUT SETUP in phase 1 before processing its data in phase 2. The
corrected build models and tests that split and was then installed.

On the corrected build:

- firmware request 1 remains version 2.61;
- loader reports ABI 1, window `0x20002400..0x20004000`, entry offset 32,
  maximum chunk 64 and state size 56;
- 20 consecutive no-op upload/start/query/stop replacements passed;
- 10 replacements passed during a continuous 48-kHz stereo PipeWire playback
  stream;
- corrupt-CRC upload was rejected, a partial upload was stopped, and an agent
  command returning an error was contained; a valid run succeeded afterward;
- explicit host disconnect/reconnect while active preserved query/stop control;
- an active generation-53 agent was followed by a normal power cycle; after
  reboot the loader reported state 0, error 0, generation 0, heartbeat 0 and
  fault 0, proving volatile state did not survive boot;
- after that reboot, simultaneous 48-kHz stereo playback and capture completed
  while five more agent replacements ran. Capture was discarded directly to
  `/dev/null`; no audio was retained. Both PipeWire tools exited successfully
  with empty error logs;
- USB remained `0e41:5064`, both PipeWire sink/source returned, and loader state
  ended idle without a fault.

## First Phase 6D module

The hash-pinned discovery agent SHA-256 is
`8553362a38f1dc79ae3adaacddcfabb2c3b66a6805fe0cca2fad88971e0808cb`.
It performs bounded read-only observations only:

- fixed effect shadows and wah word;
- the twelve previously audited non-FIFO I2S0 registers;
- fixed playback and capture ring metadata;
- the fixed five-control catalog identity and Root cache word;
- fixed DSP transmit metadata.

The live normal-state observation returned I2S state, plausible 168-word ring
descriptors, effect shadows and DSP transmit metadata. The fixed Root cache
word was zero. Consequently it is not treated as an always-live Root object or
as a current value source. The agent stopped and the loader returned idle.

## Final physical acceptance and completion

After the reset-lifetime and post-reboot discovery tests, the user played the
guitar through the TT and played phone audio over Bluetooth on this exact
installed build. Both were reported to sound great. This is direct functional
acceptance, not a clean-path frequency-response measurement: the latter remains
correctly assigned to Phase 9.

Static, loader, volatile execution, USB playback/capture, host reconnect,
reset-lifetime, ordinary guitar monitoring and Bluetooth playback gates now
pass. The installed platform also exposes the minimum bounded read-only state
needed to begin Phase 7 differential output, mute, clean-path and tone
discovery. **Phase 6 is complete as of 2026-09-01.**
