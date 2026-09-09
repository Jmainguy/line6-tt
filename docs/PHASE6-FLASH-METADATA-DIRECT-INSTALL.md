# Fixed flash metadata diagnostic: SRAM bridge installation

2026-08-31 10:43 EDT: USB stage and commit passed complete physical readback.
**Normal power cycle and execution validation remain pending.** No command
0x2a has been sent to the device. It still enumerates as bus 1 address 91.

## Candidate and scope

This opt-in candidate uses the already installed bridge callback and existing
first-element SRAM placement. It does not activate the experimental EP0
reader, AHB code, new task loop, U6 writes, or additional flash sectors.
It adds command 0x2a, IN request 0x69, index zero, length exactly 20, phase 1.
The response is the existing FLS1 ABI: three cached JEDEC bytes, capacity,
software mode and backend pointer. Only fixed SRAM is read; the pointer is
returned as a number and never followed. Cached fields are non-atomic and do
not establish live flash capacity, sector ownership or programming permission.

Flash metadata is enabled; task-table snapshots are disabled for this
diagnostic. The DSP-TX, audio, health and SD bridge paths remain included.
This is a temporary discovery build, not a reduction of the final goals.

Two builds and packages are byte-identical:

- Decoded MainCode SHA: `57d65b006d8bee8bb8fd70a47ecce1562e20e1feaec3908032904bc211c2274f`
- TMF SHA: `16467f1e0ef239c1e7c4f04744bdd148d18da8507007442762f6a6ec75111b5f`
- Hook SHA (unchanged): `420a6e56928fc9e10af8ba3ac901a86b81b6eff494d5682bc82c933c62657d31`
- Release client SHA: `e73c255d9ba61af7ef0e572426600d4ccc04a097622a83f567982a8663b0299e`
- Payload: 3248 bytes, `1001731c..10017fcc` half-open, 52 bytes headroom.

Builder verifies startup exclusion, later resident elements, secondary bytes,
all inner integrity fields, and protected images 1–9. No secondary changes.
Eight linked-ARM cases pass, checking exact source reads, destination bounds,
unaligned response, stack restoration, malformed requests and disabled task
snapshot. Native bridge tests exhaust lengths/indices/types and preserve
bridge state. Rust suites pass 58+5+5+5 tests; strict Clippy and formatting pass.
These checks do not substitute for live response/audio/recovery acceptance.

## Backup and transaction evidence

Artifact root:
`/home/jmainguy/.cache/tt-finish-build.uXpQ9s/`

Build/package directories:
`flash-metadata-direct-v1-build`, `flash-metadata-direct-v1-candidate`,
`flash-metadata-direct-v1-repeat-build`, `flash-metadata-direct-v1-repeat-candidate`.

Preflight: bridge exactly idle/error zero; ALSA card4 is TT and both its PCM
streams were closed. Other devices' active streams were left untouched.
Fresh backup in candidate directory: `preinstall-active-envelope.bin`.
SHA `e939fbf13486c5c61dfdc046b97f138e7a85652a9acd47972e885db79986a196`
matches the previously accepted DSP-TX image, not the earlier task image.
Validated exclusive rollback extraction: `rollback-image-00-decoded.bin`,
221904 bytes, SHA `a7624e0725c9311254d00f54088350aec38a4b39e76be5d4aaa891b0b91e8c8a`.
Outer/inner CRCs and loader elements passed.

The native client's stage compared the active hash above, then verified the
staged physical bytes. It reported:

```text
staged_bytes=222396
staged_sha256=6913809f0264c16e477219a5b3a84cd2f1676716df538f0ace5490c63e5a7bae
active_slot_changed=false
```

Commit used that exact staged hash and returned:

```text
commit=verified active_sha256=6913809f0264c16e477219a5b3a84cd2f1676716df538f0ace5490c63e5a7bae
bridge_state=3 error=0 total_length=222396 next_packet=3475 payload_crc=0x388c1090
```

## Required next observation

One normal power cycle, no buttons held. No SD removal. Require new USB
enumeration, clean boot-idle bridge and fresh physical backup matching the
committed hash before issuing `flash-metadata-snapshot
--confirm-flash-metadata-firmware`. The confirmation flag is an operator guard,
not device authentication; never infer execution from a successful commit.
Collect monitor health before/after and audio-ring metadata, preserving raw
outputs. Do not invoke the disabled task-snapshot command. Do not infer audio
stability, clean guitar, RecoveryCode acceptance or Phase 6 completion.

Correction to the earlier status response: the successful DSP-TX postboot
report is timestamped August 30 **18:33 EDT**, later than the task snapshot's
18:05. See `PHASE6-DSP-TX-INSTALL.md` and its boot-check-02 report.

## Guarded collector and pre-reboot check

`tools/validate_flash_metadata_boot.py` now pins the release-client hash,
requires changed enumeration and exact clean bridge status, verifies a fresh
active-envelope backup including its CRCs/hash, checks enumeration stability,
then collects FLS1 and before/after health plus audio-ring metadata. Reports
retain raw command output and distinguish collection from acceptance. It never
resets, writes firmware, opens PCM or follows the returned backend pointer.
Four tests pass, including rejection paths that prove no new command is sent.

The first execution stopped at the pre-reboot enumeration guard: bus 1/device
91 and committed state 3 remained present. Only bridge-status was sent.
Report: `flash-metadata-direct-v1-candidate/boot-check-01/report.json` under
the artifact root above. This is a failed preflight, not a firmware failure
and not a running background wait. Use a fresh output directory after reboot.

Further collector regression coverage: **9 tests pass in 0.10s**. The full
mocked command sequence uses a CRC-valid stock envelope and tests wrong image,
mid-preflight re-enumeration, diagnostic timeout, malformed response and normal
collection. Wrong-image/re-enumeration cases stop after backup, before the new
command. Timeout is preserved and never retried. Successful collection still
leaves audio acceptance and firmware-write flags false. No hardware behavior
is inferred from these mocked cases. A subsequent real status check still
showed bus 1/device 91 and committed state 3; reboot remains pending.

## Successful live diagnostic after reboot

2026-08-31 10:50 EDT: user reported reboot; collector observed USB 1/95,
clean boot-idle bridge, and a fresh complete active backup matching
`6913809f0264c16e477219a5b3a84cd2f1676716df538f0ace5490c63e5a7bae`.
All seven commands succeeded, enumeration stayed stable, and the final bridge
was idle/error zero. Evidence: `boot-check-02/report.json` and
`boot-check-02/active-envelope.bin` in the candidate directory above.

The first live FLS1 response was:

```text
464c5331ef4013000000080001000000407a0010
cached JEDEC: ef4013
cached capacity: 524288 bytes (512 KiB)
software mode: 1
backend pointer: 10007a40
```

The capacity matches the recovered initializer relation `1 << 0x13`, and
the backend pointer matches the statically registered object. This is now
a real TT observation of cached driver fields, not a fixture prediction.
It is not an independent direct JEDEC transaction or flash-capacity test.
The candidate sector `30000..40000` lies within the reported capacity, but
its contents/ownership and safe programming path remain unproved.

Before and after: CPUID `412fc231`, AIRCR `fa050000`, SHCSR/IPSR zero.
Playback/capture ring metadata showed zero occupancy/counters/errors and
the expected storage pointers. Both ALSA streams were stopped; no PCM was
opened or audio recorded. This proves diagnostic execution and post-read
responsiveness, not audio-load stability, bypass, recovery or Phase 6 completion.
