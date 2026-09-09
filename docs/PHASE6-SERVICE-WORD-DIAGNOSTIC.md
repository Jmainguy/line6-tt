# Fixed service-record SRAM diagnostic

Offline opt-in `TT_SERVICE_WORD_EXPERIMENT=1` adds command2d, exact
setup002d69c0, phase1, length12, index0..600. Response SWV1, echoed index,
one aligned volatile32-bit SRAM word. No pointer is followed or written.

- Index0..127:10004368..10004568,512 bytes containing the sixteen currently
  observed32-byte LPC object slots.
- Index128..600:10006940..100070a4,1892 bytes containing the fixed descriptor
  backings and intervening ordinary SRAM.

Sources: live16-record table in PHASE6-READ-POLICY-BINDINGS.md; pinned static
service metadata100162c4,20-byte stride; descriptor initializer10087984 bounds
count by supplied capacity and writes20-byte descriptors. Largest backing end
is GuitarProc10006eb0 +25*20 =100070a4. Object span ends at the last observed
pointer10004548 plus32. These are fixed numeric snapshot ranges, not a dynamic
promise that every object is allocated or retains the same identity.

Reading ordinary SRAM is distinct from trusting its contents as live bindings.
Partial initialization, slot reuse, teardown, padding and non-atomic reads are
explicitly possible. The sample must not directly populate a transmit policy.
The original monitor's allowlist is unchanged, and this diagnostic offers no
host-supplied address, count, pointer chain, DSP command or MMIO access.

`tests/test_service_word_direct_bridge.py` compiles and executes actual linked
code with four accepted boundary words and six index/length/phase/direction
rejections. Acceptance reads exactly one aligned word, preserves response
guards and SP, and returns pointer-looking deadbeef data without dereferencing
it. Rejections read no source. All guest writes stay in output/length/stack.
**10 tests passed in0.68s.** This is a separate opt-in diagnostic test build,
not yet combined with the installed AHW1/DTX1 variant or packaged/installed.

Next: strict host collector/decoder, combined relocated build, deterministic
archive and command tests, and installation only with preserved current
rollback. Do not send command2d to the currently installed firmware. No live
service-object or descriptor contents below the old monitor range have yet
been read. All Phase6 binding and lifetime gates remain in force.

## Native collector implemented offline

`src/service_dump.rs` collects601 words exactly once in ascending index order,
validates exact12-byte SWV1 replies and full32-bit echoed index, and stops on
any transport/length/magic/index failure without retries. Output is2404 bytes:
first512 object-slot bytes then1892 descriptor-region bytes. Tests verify both
sides of the range transition and final address100070a0, plus failures at the
transition without further requests. Raw values are not interpreted as pointers.

CLI `service-dump OUTPUT --confirm-service-word-firmware` checks explicit
operator confirmation before file creation or USB access. It exclusively
creates output, collects fully before writing, syncs and checks file readback.
Failure can leave an empty reserved file or a disk-error partial file; existence
alone is not acquisition success. The confirmation flag is not automatic
firmware authentication. No arbitrary address/count parameter is exposed.

Native tests pass65+5+5+5 (80 total), and strict all-target Clippy passes.
The first full test run hit the already-known /tmp disk quota in three journal
tests; rerunning with the established task TMPDIR passed all tests. No evidence
was deleted. A debug CLI call without confirmation rejected before creating
its output; no command2d was sent. The pinned release client was not rebuilt
or replaced, preserving current combined-boot validation hashes.

Next remains combined firmware packaging and tests, then release-client build,
exact rollback/preflight, installation and postboot collection. The service
diagnostic itself is still not installed or live-validated.

## Combined relocated candidate verified offline

The initial combined build failed at the obsolete intermediate local-state
link ceiling. No firmware was produced or installed by that failed attempt;
its artifact directory `ahw-dtx-service-20260831` is not a candidate.
The build now supports explicit compile-only mode for the variant objects,
followed by the existing relocated linker with its unchanged near/AHB bounds.
The accepted baseline still builds in normal mode and must match exactly
before variant compilation. Native regressions run in either mode; test
builders explicitly clear the new flag when requiring a normal linked image.

Two independent successful builds are preserved under
`evidence/derived/firmware/phase6/ahw-dtx-service-relocated-20260831/`:

- MainCode222348 bytes SHA256
  a131b3625729c5b84e420720719b27d07086711ec797db7b1a56796ca2b7d772.
- Full TMF SHA256
  7b08fdde866a17f9ad1536ebbdde44356af5e0a3fac612072bc271c3edd6211a.
- Near code2766 bytes,534 bytes remaining; bridge state remains548 bytes
  at200020a4. AHW1, DTX1 and SWV1 coexist; no old diagnostic is removed.

Compared with the currently running combined AHW1/DTX1 candidate, all2136
changed bytes are confined to existing near-code storage and primary CRC.
Descriptor geometry, relocated state, other elements and secondary remain
byte-exact. `current-runtime-rollback.bin` preserves that running candidate;
the builder's original `rollback-image-00.bin` remains the older baseline.

All26 AHW/DTX/SWV boundary cases pass against the saved relocated code itself,
including rejection without extra source reads, exact return lengths and
pointer-looking source data. The saved image also passes actual packaged
bridge execution, modeled SD failure/retry/rollback to the current runtime,
and acquired TT bootloader validation/loading/handoff/first-task startup.
SWV1 boundaries respond without changing bridge state or issuing SD calls.
This does not substitute for physical service-memory acquisition.

The successful candidate is not installed yet. Release client build and exact
fresh physical rollback/preflight remain before installation; no device traffic
or flash change occurred during this combined-build verification.

## USB installation

Subsequent installation preflight found USB1/99, idle/error0 bridge, clean
health and both ALSA substreams closed. A fresh physical222860-byte backup
`preinstall-active.bin` matched envelope SHA256
dc296b65ee0fb1ed833e87f52e1b61ca322f672d93222bdbae25bc931cef388b.
Independent inner/outer validation equals `current-runtime-rollback.bin`.

The prior release client was preserved as `client-before-service`. The new
release build SHA256 is
d6b1894c368ee026c8960956a4419806381d6f5f86ee1348ab7967919215bac6.
Historical combined-boot validators keep their old client pin; use a new
service-build validator or explicitly reviewed preflight for this installation.

Staging used the exact fresh active hash and tested `build1/image-00-decoded.bin`,
with the explicit state-change flag. It returned222860 bytes and staged SHA256
943827f714997a2143a7e396e41486bd14643aec53deea7db311aef8adcadce9,
active_slot_changed=false. Commit used that exact staged hash.
The new service read must not be issued until a normal reboot and exact
physical image/health verification. No U6 program/erase or tone change is
part of this installation. The previous AHW1/DTX1 code remains running until
that restart; the newly stored image also preserves those diagnostics.

Commit returned verified physical active SHA943827f7...adcadce9. Final bridge
state3/error0, total222860, packet3483, CRC7cdf450b; health remained
CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0. No command2d was sent. Runtime
service-snapshot acceptance is pending one normal power cycle, without
buttons or SD removal.

## Offline service-record join prepared while restart is pending

USB remains1/99 with committed state3/error0 CRC7cdf450b; command2d has not
been sent. `tools/decode_service_snapshot.py` now joins before/after fixed
service-table transcripts with one exact2404-byte SRAM acquisition offline.
It requires table equality, validates table metadata against pinned firmware,
and resolves only offsets within the saved object/descriptor ranges. Missing,
out-of-range or unaligned object pointers are reported unavailable, never
followed through device reads. Descriptor counts/spans remain bounded.

It separates object+4's observed peer-handle word from object+16's model
identity word, and descriptor key/tag/wire-ID fields. Tag padding is preserved
as uninterpreted bytes. Names come only from the pinned image5 catalog;
scalar tags are candidates, not read authorization. Matching table copies
do not exclude ABA replacement or object reuse, so lifetime/submission and
live-binding flags remain false in every output.

Six combined decoder tests passed in0.17s: raw field separation and padding,
changed-table/length rejection, unavailable object pointers, and prior table
CRC/metadata checks. SRAM values in these new tests are synthetic; no live
peer handle or property descriptor has been acquired yet. After normal boot,
verify the exact stored image and health, read the table before and after
service-dump, then use this offline decoder without authorizing DSP sends.

## Successful boot and first live service acquisition, USB1/100

The next check found enumeration1/100, idle/error0 and clean health. Fresh
`postboot-active.bin` matched installed envelope SHA943827f7...adcadce9;
independent inner/outer validation returned the saved candidate exactly.
Before/after table transcripts `table-before.txt`/`table-after.txt` match.
`service-first.bin` and `service-repeat.bin` are identical2404-byte snapshots,
SHA2567f8fb2d30f7204c2da64d159de40ced38284506629a30add801fa8877c3cf40c.
`service-decoded.json` joins those fixed records using the pinned catalog.

Concrete observed mappings (hex handle, decimal wire ID/tag):

| Service | Observed peer-handle word | Property | Wire ID | Tag |
| --- | --- | --- | --- | --- |
| Root | 00314000 | GuitEnable | 3 | 2 |
| Root | 00314000 | GuitInputGain / GuitOutputGain | 1 / 8 | 3 / 3 |
| Root | 00314000 | MainOutL / MainOutR / Ampout / Headphone | 2 / 5 / 6 / 7 | 1 |
| GuitarProc | 0031406f | FX1Enable / FX2Enable / FX3Enable / FX4Enable | 15 / 14 / 13 / 12 | 1 |
| GuitarProc | 0031406f | CabEnable / StudioMode | 21 / 22 | 1 |
| Amp | 00315030 | Bass / Mid / Treble / Drive / Presence | 1 / 2 / 3 / 4 / 5 | 3 |

These are descriptor identities, not current property values or guaranteed
control semantics. Amp's observed model-identity word is77; it has not been
equated to a model name here. Empty LiveCab/StudioCab descriptor lists remain
empty even though their object handle words are nonzero. Saved JSON contains
all16 objects and bounded properties. Non-atomic equality does not close
allocation/lifetime or ABA hazards, and no live binding is authorized yet.

After repeat acquisition AHW1 remained SHA9eb028ec...a11f82a, DTX1 showed
the same empty-ring metadata10008a0c/200/1c/1c/34e1c/34e1c/34e1c/34e1c.
Health stayed CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0; bridge idle/error0.
No PCM recording, DSP request, tone change, SD write or reset occurred during
these reads. Normal boot and bounded service acquisition passed; broader
audio-load/recovery acceptance and Phase6 completion are not claimed.

## Short live service-diagnostic duplex acceptance

`tools/validate_service_audio_smoke.py` pins the current release executable
(d6b1894c...15bac6), physical envelope (943827f7...adcadce9) and decoded image
(a131b362...d772). It refuses an occupied TT PCM, checks bridge idle and CPU
health, validates a fresh physical envelope before opening audio, and never
flashes, resets or submits a DSP frame. Reports preserve all command results
and owned-process outcomes, with cleanup on failure.

Live evidence is in `evidence/derived/firmware/phase6/ahw-dtx-service-audio-20260831/`.
USB stayed1/100 throughout. Twenty-second stereo48-kHz S32_LE playback from
/dev/zero and capture to/dev/null both exited0 without reported XRUNs. Playback
PID1226925 and capture PID1226926 were RUNNING before/after service acquisition;
their hardware pointers advanced from2304 to6912. Observed ring occupancy was
84 playback/76 capture words, with the four trailing raw fields zero in each
snapshot. Both ALSA substreams closed afterward. Architectural health stayed
CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0; bridge idle/error0.

The2404-byte live service snapshot under duplex load had SHA256
7f8fb2d30f7204c2da64d159de40ced38284506629a30add801fa8877c3cf40c,
identical to the earlier idle acquisition. This is an observed fixed snapshot,
not lifetime/ABA exclusion or authorization to read DSP properties. No PCM was
retained. DTX1 and audio-ring raw outputs are saved in report.json.

This closes the short USB-duplex smoke check for the installed service-word
diagnostic, not long-duration stability, Bluetooth-load testing, analog signal
quality, clean guitar bypass, new lifecycle-guard installation, or recovery
acceptance for a future candidate. Phase6 and later gates remain incomplete.
