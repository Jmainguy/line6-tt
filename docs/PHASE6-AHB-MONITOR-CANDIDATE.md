# AHB monitor execution candidate — offline, not installed

Purpose: prove a usable instruction-fetch path in AHB SRAM while preserving the
existing monitor, USB bridge/rollback, AHW1, DTX1 and SWV1 diagnostics. This is a
step toward enough executable space for the full reader, not the reader itself.

`build_ahb_state_candidate.py --with-dsp-tx --with-service-word --with-ahb-monitor`
builds the existing monitor in `.ahb_monitor` at200022c8 immediately after the
548-byte bridge state. Bridge and CRC code remain in local SRAM. The packager
extends the third load element with explicit alignment, refreshes checksums,
preserves the dispatcher hook/earlier payload and secondary image, and verifies
a full TMF round trip preserving all later image records. Existing state-only
packaging remains the default. Empty/oversized AHB monitor extents are rejected.

Artifacts: `evidence/derived/firmware/phase6/ahb-monitor-candidate-v2-20260831/`.
Two builds match exactly:

- MainCode SHA256 b9ae485d95798da871e8c59ab999e0aee0f52ac937632ee2c2ead71607e7fe4c
- TMF SHA256 1e12da3e9c20b282150a8873e586a44c87b933d72823dd1b62e1ff2a8acbae65
- Decoded length222840; AHB monitor492 bytes; state548 bytes.
- Local code2306 bytes, leaving994 bytes (460 more than installed SWV1 build).

The first build attempt is retained in `ahb-monitor-candidate-20260831/`.
It failed ELF layout with inherited load-address offsets; explicit AT addresses
for near/state/monitor sections fixed the linker arithmetic without changing
runtime ceilings. No candidate from the failed attempt was installed.

`test_ahb_monitor_candidate.py`: four tests pass in0.14s. The packaged image
executes actual AHB monitor code and local CRC code in Unicorn for ping,
capabilities and unknown-command rejection, producing exact preexisting wire
responses and bounded writes. Empty/oversized code rejection is checked.
The acquired TT bootloader stream-validator/loader/first-task composition also
passes with this exact candidate supplied as image0. This is modeled loading,
not hardware AHB instruction-fetch acceptance.

Before installation: exercise the full bridge/diagnostic command and interrupted
commit/reverse-update harness with this layout, compare against the currently
installed triple-diagnostic image, and retain that exact current runtime as
rollback. The builder's `rollback-image-00.bin` is the older AHW1 baseline,
not the current triple-diagnostic runtime. Do not confuse the two.

No device write, reset, DSP request or installation occurred. Hardware normal
boot, bounded monitor calls, audio-load stability and recovery/rollback remain
required; this candidate does not activate property bindings or change tones.

## Full bridge failure/retry/reverse-update check and live rollback capture

The bridge harness now preserves executable bytes immediately after its548-byte
state instead of overwriting the first AHB instruction with a synthetic sentinel.
It compares the entire remaining AHB tail after each command. The candidate test
uses current triple-diagnostic image a131b362...d772 as the prior image, not the
older AHW1 baseline. Actual candidate code executes stage, CRC verify, injected
second-payload-sector commit failure, retry, and exact reverse update. Payload
sectors are written first, header last; the failure stops further writes and
leaves the header unchanged. Retry retains staging/RAM state. This is **not** a
power-loss-atomic recovery proof.

The actual AHB monitor ping plus AHW1/DTX1/SWV1 boundary reads execute at initial
idle, error, committed and reversed states without modeled SD activity during
reads or code corruption. Candidate tests: **5 passed in43.22s**. Only SD leaves
are modeled for the update flow; hardware instruction-fetch remains untested.

Fresh live preflight found USB1/100, both PCM streams closed, bridge idle/error0
and CPU health CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0. Read-only bridge backup
retained `preinstall-active-envelope.bin` (222860 bytes, SHA256
943827f714997a2143a7e396e41486bd14643aec53deea7db311aef8adcadce9).
Independent envelope validation extracted `current-runtime-rollback.bin`, SHA256
a131b3625729c5b84e420720719b27d07086711ec797db7b1a56796ca2b7d772.
Use these for current-runtime rollback, not the builder's old baseline artifact.
No firmware write or reset was sent during preflight. Candidate remains uninstalled.

## USB installation committed; normal restart pending

Subsequent preflight again verified the pinned client/candidate, clean health,
bridge idle and closed ALSA streams. Initial stage invocation was rejected by
the CLI's explicit state-change flag guard before staging; the authorized
firmware-install command was then repeated with that flag and the exact current
physical envelope SHA confirmation. Stage verified223352 bytes and physically
reread SHA25632091a6eba958272e8d5e8f0ec73d06b1b72d2274b5f700c90b39aafb4919b46.
The active slot was unchanged during staging. Commit using that exact staged
hash returned `commit=verified` with the same active physical hash.

The new image is stored for the next boot, not yet executing: no software reset
was sent. One normal power cycle without held buttons is needed to establish
AHB instruction-fetch acceptance. Before/after diagnostics must distinguish the
old running monitor from the new stored image; a successful commit alone is not
boot validation. Exact current-runtime rollback files remain retained alongside
the candidate. No U6 programming or tone/routing change was issued.

## Postboot acceptance prepared while restart is pending

The next check still found USB1/100, bridge state3/error0, length223352,
packet3490 and CRC98d007f1. No restarted runtime is inferred.
`validate_service_audio_smoke.py --ahb-monitor` now selects the exact candidate
image/envelope hashes, rejects the old USB epoch or a non-idle bridge, verifies
the live492-byte AHB monitor against the packaged load element before and after
the existing20-second discarded-PCM duplex check, and preserves its report.
The historical SWV1 profile remains the default with its original hash pins.

Two offline tests pass in0.06s: old epoch/non-idle rejection and exact code-byte,
length and image-identity checks. A live preboot invocation correctly rejected
USB1/100 after bridge-status, before backup, monitor calls or PCM opening;
its report is retained under `ahb-monitor-preboot-rejection-20260831/`.
This is expected guard behavior, not failed execution of the new firmware.
One normal power cycle remains required for hardware AHB-code acceptance.

Acceptance preflight now has five additional mocked integration failures:
old epoch, occupied PCM, bad health, wrong physical image, and mismatched AHB
code. Each preserves a failure report, stops at the expected command, and
never opens PCM. Together with byte/boot checks: **7 passed in0.09s**.
The successful AHB profile also repeats architectural health after its final
code dump, so a late diagnostic fault cannot be hidden by the earlier check.
The subsequent live check still showed USB1/100 and committed state3/error0;
no restart or additional firmware writes occurred.

## Normal boot and live AHB execution accepted, USB1/101

After the user power-cycled, USB enumerated1/101 with bridge idle/error0.
`validate_service_audio_smoke.py --ahb-monitor` completed successfully; evidence
is in `evidence/derived/firmware/phase6/ahb-monitor-boot101-20260831/`.
Fresh physical active envelope SHA256 matches
32091a6eba958272e8d5e8f0ec73d06b1b72d2274b5f700c90b39aafb4919b46;
the inner image matches b9ae485d...7e7fe4c. Successful monitor-health responses
on the new boot, combined with the pinned relocated call path and matching live
492-byte code, support actual AHB monitor instruction execution.

Before/after8028-byte AHB dumps are identical, SHA256
486175892e8c7785e3c79fa6b0e891f869bfed1d491d7d44ed7ed51758391099.
Twenty-second stereo48-kHz S32_LE playback PID1243452 and capture PID1243453
both exited0 without reported XRUNs. Both were RUNNING around diagnostics;
hardware pointers advanced2303->7055. Playback was silence from/dev/zero;
capture went to/dev/null, with no PCM retained. Both substreams closed normally.
The service snapshot remained SHA7f8fb2d3...cf40c, matching prior acquisitions.
Four health checks returned CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0; USB stayed
1/101 and bridge remained idle. No firmware writes or resets occurred in validation.

The restart blocker is resolved. The492-byte monitor placement now has normal
boot, live byte verification and short duplex evidence, freeing460 local-code
bytes while preserving diagnostics. This does not prove arbitrary AHB ownership,
all future code layouts, long-duration stability, Bluetooth-load behavior,
physical rollback/recovery for this candidate, or completion of Phase6.
