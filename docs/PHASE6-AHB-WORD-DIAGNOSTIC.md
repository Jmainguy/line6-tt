# Bounded pre-relocation AHB observation

Offline opt-in `TT_AHB_WORD_EXPERIMENT=1` adds command 2c to the existing
unrelocated bridge. It replaces the DSP-TX diagnostic in that build. Use with
flash-page/task/metadata opt-ins disabled; nothing currently installed changes.

Exact ABI: setup0=002c69c0, phase=1, wLength=12, wIndex=0..2006. Response is
12 bytes: ASCII AHW1, index u32 little-endian, one aligned volatile u32 from
200020a4+index*4. First/last reads cover exactly 200020a4..20004000, half-open.
Other indices, lengths, phases and directions do not admit this diagnostic.
No pointer traversal, RAM/register write, controller operation or mask change
is added. Each response is one word; a full acquisition is non-atomic.

The physical range is within LPC1820's first 16-KiB AHB SRAM from local
UM10430 table 5, not the USB/ETB bank or unimplemented inter-bank gap. Reading
this candidate tail does not claim that it is unused or safe to overwrite.

`tests/test_ahb_word_direct_bridge.py` compiles the actual near bridge and
executes its linked function. Nine boundary/direction/length/phase cases assert
exactly one aligned source read on acceptance and none on rejection, exact
response/index, stack restoration, bounded response writes and sentinels.
No AHB/MMIO writes are admitted by the harness. The build fits the unchanged
near SRAM ceiling and runs existing native monitor/bridge regressions.

Next: implement a strict fail-fast host decoder/collector, repeat the candidate
build, preserve rollback and install only after the existing acceptance checks.
No request 2c may be sent to the currently installed flash-page firmware.
The diagnostic is not yet packaged, installed or live-tested.

## Native host collector

`src/ahb_dump.rs` validates exact 12-byte AHW1 replies and their echoed word
index, collects indices 0..2006 once each, and stops on the first transport,
length, magic or index error. The result is exactly 8028 bytes. No retry,
address input or partial-success return is present.

CLI `ahb-dump OUTPUT --confirm-ahb-word-firmware` requires explicit confirmation
before file creation or USB opening. It exclusively creates OUTPUT, collects
all words before writing, syncs and checks disk readback, then prints size/SHA
and non-atomic/non-authorization labels. Failure can leave an empty reserved
file (or a partial file after a disk error); file existence is not success.
The flag is an operator assertion, not automatic firmware authentication.

Rust suites pass **63+5+5+5 tests**; strict all-target Clippy passes. Decoder
tests cover exact extent/order, short/long/wrong-magic/replayed responses and
transport failure with no subsequent request. A CLI call without confirmation
rejected before creating its output; no USB command was sent. The diagnostic
firmware must still be packaged and verified before installation or use.

## USB installation, 2026-08-31 11:46 EDT

Two independent candidate builds match: MainCode SHA256
`4dea73f72484daa60f866cb672e6bef61e2b104105b2f4106ea1f4145ee10abf`,
TMF `2544b396eeaca7cab0329ed8d20f36a23bbbc44a31516bb9f29c189ae0b5537c`.
Near payload 3160 bytes, 140 bytes headroom; bridge state remains local.
Primary later elements, internal-flash secondary and archive images 1–9
remain exact. AHW1 alone is enabled among the diagnostic opt-ins. No AHB
allocation/relocation was installed.

Artifacts: `/home/jmainguy/.cache/tt-finish-build.uXpQ9s/ahb-observe.lFh5h1/`,
subdirectories build1/build2 and candidate1/candidate2. Release client SHA
`4a034e30f5076bd42a85a97eb2093be5b3838695856dd4e1b123260dd5767ce8`.

Preflight USB 1/96, bridge idle/error zero, both TT PCM substreams closed,
health CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0. Fresh `preinstall-active.bin`
matched accepted envelope deace1139480868e8f148f73c51de1b3bc5cce244ee7f25b12215704f0806811.
Exclusive `rollback-image.bin` extraction validated inner/outer CRC and matched
accepted MainCode cfcf29df4dfe6acf7fccc8a1858d86e51b0d5f0fe49e8ee1553faa839ed16b0d.

USB staging returned 222308 bytes, SHA
`bf7f9c11334d6ccde351153160c92063a0e9b11f6a29d9742830fcde20bae8e4`,
active_slot_changed=false. Commit returned verified physical active readback
with that same SHA. Architectural health remained clean afterward. The first
stage invocation omitted the required CLI state-change flag and was rejected
before device access; the authorized invocation with that flag succeeded.

**Awaiting normal reboot/runtime acceptance.** Current running code is still
the previous flash-page diagnostic. Do not send AHW1 yet. After reboot verify
enumeration/bridge-idle/health and fresh active-envelope hash, then acquire two
exclusive AHB dumps. No read result, audio stability or placement permission
is claimed from this installation alone. No U6 erase/program occurred.

## Post-install continuation

Recheck still showed USB 1/96 and committed state 3, total222308, packet3474,
CRC6100191d; health remained clean. This is the old running session, not a
normal boot of AHW1. No command 2c was sent.

Prepared read-only `tools/compare_ahb_dumps.py`: requires two exact 8028-byte
acquisitions, records both hashes, changed aligned words with absolute addresses,
and nonzero-byte counts. It explicitly denies atomicity/placement authority;
stable or zero-filled observations alone cannot establish non-use. Five tests
pass, covering both boundary addresses, byte order, unchanged zeros and invalid
lengths. Acquisition still awaits one normal device reboot.

## Successful normal boot and first live acquisitions

After the user's reboot, USB changed from 1/96 to **1/97**, bridge returned
idle/error zero, and architectural health was CPUID412fc231 AIRCRfa050000
SHCSR/IPSR0. Fresh `postboot-active.bin` physical backup matched the installed
envelope bf7f9c11334d6ccde351153160c92063a0e9b11f6a29d9742830fcde20bae8e4.
The release executable matched its recorded SHA before issuing command 2c.

Two exclusive complete AHW1 acquisitions succeeded, 8028 bytes each, SHA256
`35a828a91a0acead1cde6322a72c39b4cabfb8f788e12fc6dac6c82899aaace0`.
Originals are `ahb-first.bin` and `ahb-repeat.bin` in the installation artifact
directory; durable copies are under `evidence/acquisitions/u6-20260831/`.
Each index/response and disk readback was validated by the Rust collector.
Comparison reports zero changed words and **7972 nonzero bytes**. Initial
hex inspection is non-textual and does not identify an owner. Do not label
these bytes uninitialized, random, encrypted, or unused from appearance alone.

Health remained clean between/after reads; bridge remained idle/error zero.
Both audio ring snapshots reported zero indices/counters/errors and expected
capacity/pointers. No PCM stream or recording was opened in this acceptance.
Thus normal boot and bounded idle-read behavior are live-proven, not audio-load
stability, ownership/non-use or relocation safety. Next compare under separately
identified operating conditions and correlate any changes with static owners.
No additional reboot is needed for those observations.

## Known-state USB playback differential

At USB 1/97, with playback initially closed and health clean, acquired a fresh
pre-playback dump. Ran `aplay -D hw:TT,0 -t raw -f S32_LE -c 2 -r 48000
-d 10 /dev/zero`: ten seconds of stereo digital silence, no capture/recording.
During the acquisition ALSA reported RUNNING, hw_ptr65135/appl_ptr84047.
Playback ring indices were 6c/2e, counters2015e/200f4, occupancy106 words;
capture-side device ring indices48/90, counters201c0/20178, occupancy72.
Both ring error fields were zero. Advancing device capture-ring counters do
not mean a host recording was opened.

The during-playback AHB dump matched the pre-playback dump. Aplay exited zero
without reporting an underrun; ALSA subsequently reported closed. The final
AHB dump also matched. All three are 8028 bytes with SHA256
35a828a91a0acead1cde6322a72c39b4cabfb8f788e12fc6dac6c82899aaace0.
Health remained CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0 and bridge idle/error0.
Durable copies: `evidence/acquisitions/u6-20260831/ahb-pre-playback.bin`,
`ahb-during-playback.bin`, `ahb-post-playback.bin`.

This provides a bounded known-state playback observation, not long-duration
audio stability, physical output measurement, capture/Bluetooth differential,
or proof that transient writes never occurred between samples. No sample rate,
tone, routing, firmware or user audio recording changed.

## Capture and duplex differentials

USB remained 1/97. Ran ten seconds of direct ALSA capture, S32_LE stereo
48 kHz, into `/dev/null`; no samples were retained. ALSA capture was RUNNING
during the AHB acquisition (hw_ptr63455/appl_ptr60047). Capture-ring counters
1f468/1f41c advanced with zero error fields; playback ring stayed idle. The
capture process exited zero with no overrun report, then the substream closed.

Next ran the same ten-second capture concurrently with ten seconds of silent
playback. Both substreams were observed RUNNING: playback hw_ptr130319/
appl_ptr150047, capture hw_ptr65136/appl_ptr60000. Playback-ring counters
3feb6/3fe54 and capture-ring counters3ff1c/3fed0 were active, error fields zero.
The processes started about 1.36 seconds apart, so this is overlapping duplex,
not a claim of ten seconds of precisely synchronized duplex. Both exited zero
without reported XRUNs; both endpoints were verified closed afterward.

During capture, during duplex and after duplex, AHB acquisitions all matched
the baseline SHA35a828a91a0acead1cde6322a72c39b4cabfb8f788e12fc6dac6c82899aaace0,
8028 bytes each. Durable copies under `evidence/acquisitions/u6-20260831/`:
`ahb-during-capture.bin`, `ahb-during-duplex.bin`, `ahb-post-duplex.bin`.
Health stayed CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0; bridge idle/error0.

These bounded observations add host capture and duplex conditions to playback
and idle. They do not establish Bluetooth/control/preset paths or exclude
transient/dormant writers. No relocation, DSP bypass, rate change or retained
audio recording occurred.

## SD-read differential and descriptor follow-up

Before/after a complete physical MainCode backup over the existing bridge,
AHB acquisition SHA remained 35a828a91a0acead1cde6322a72c39b4cabfb8f788e12fc6dac6c82899aaace0.
Backup returned 222308 bytes and the exact installed envelope SHA
bf7f9c11334d6ccde351153160c92063a0e9b11f6a29d9742830fcde20bae8e4.
Artifacts pre-sd-read.bin, post-sd-read.bin and sd-read-observation.bin are in
the recorded installation directory. Bridge remained idle/error0 and health
clean. This is a before/after SD-read observation, not concurrent sampling or
a write/erase test. Bluetooth activity has been requested from the user but
has not yet been confirmed or classified as an observed condition.

Separately, `tests/test_ahb_sd_descriptor.py` executes stock builder 1000c890
for a 512-byte transfer from the proposed relocated sector buffer 200020c8.
With only SD reset completion modeled, it creates descriptor words
8000001c/00000200/200020c8/100002f8 at 100002e8, then publishes that descriptor
base to 40004088. Writes stay within one descriptor, bounded stack and the
two expected MMIO registers; neighboring sentinels remain intact. One test
passes in 0.08s. This verifies descriptor pointer/length construction, not
physical SD DMA reachability or asynchronous controller behavior.

## User-confirmed Bluetooth playback differential

The user confirmed Bluetooth playback on 2026-08-31. Two acquisitions during
that condition returned 8028 bytes each, both matching the idle/USB-audio
baseline SHA256
35a828a91a0acead1cde6322a72c39b4cabfb8f788e12fc6dac6c82899aaace0.
There were zero changed words and 7972 nonzero bytes in each snapshot.
Durable copies are `evidence/acquisitions/u6-20260831/ahb-during-bluetooth-first.bin`
and `ahb-during-bluetooth-repeat.bin`.

USB remained 1/97; bridge idle/error0. Health during and after acquisition was
CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0. Playback ring occupancy was zero,
capture-side occupancy108; these counters alone do not identify Bluetooth
traffic. The operating condition is user-confirmed, not protocol-decoded.
No host PCM recording, firmware write or reboot occurred during this check.

This adds Bluetooth playback to the observed conditions; sequential word
reads do not exclude transient writes or establish unused-memory ownership.
