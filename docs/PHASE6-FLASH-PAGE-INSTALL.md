# U6 read-only page diagnostic installation

Update: normal boot and two complete U6 reads subsequently succeeded at USB
1/96. See PHASE6-U6-LIVE-ACQUISITION.md for hashes, stock-bank comparisons and
health observations. The pending statements below describe installation time.

2026-08-31 11:06 EDT: **committed through USB with complete physical readback;
normal reboot and runtime validation pending**. Pre-install USB epoch 1/95.
No FRP1 command has been sent. No U6 write/erase was performed.

Revision 5 retains revision 4's fixed extent, privilege and hardware status
guards. Status/capacity rejection now returns 12 bytes: FRS1, raw STAT, cached
capacity, all little-endian. It reads no flash on rejection. Privilege rejection
still returns zero length before special-register manipulation. Successful
responses remain 24-byte FRP1/page/16-byte data. Host decoding records FRS1
values as an error and stops, never treating them as dump data or retrying.
Unknown controller revisions remain rejected; stock bit2/manual bit0
discrepancy has not been assumed resolved.

Two complete builds match exactly. Payload 3268 bytes, 32 bytes SRAM headroom.
Builder checks preserve later resident elements, secondary bytes and images
1–9. Page/metadata/exception suites: 74 tests in 1.59s. Rust suites:
61+5+5+5 tests, strict Clippy passed. Native bridge regression ran in both
builds. Default diagnostic paths remain unchanged outside this opt-in build.
Task, FLS1 and DSP-TX snapshots are unavailable in this temporary dump build;
audio snapshots, monitor and SD update/rollback bridge remain present.

Artifact root `/home/jmainguy/.cache/tt-finish-build.uXpQ9s/`:
`flash-page-direct-v5-build`, `flash-page-direct-v5-candidate` and their
`-repeat-` counterparts.

- MainCode SHA: `cfcf29df4dfe6acf7fccc8a1858d86e51b0d5f0fe49e8ee1553faa839ed16b0d`
- TMF SHA: `fa7933d84e147004ca2bc119c505c0a959117001f6bd66177d3c8907709aa4e1`
- Client SHA: `4e1ad39c15b34a00a7f9132925f6883e691978c3e7e286e0bd05b07ca4ca69cc`

Preflight: idle/error-zero bridge; both TT PCM endpoints closed. Fresh active
backup `preinstall-active-envelope.bin` matched accepted FLS1 envelope
`6913809f0264c16e477219a5b3a84cd2f1676716df538f0ace5490c63e5a7bae`.
Validated exclusive rollback extraction `rollback-image-00-decoded.bin`:
221884 bytes, SHA `57d65b006d8bee8bb8fd70a47ecce1562e20e1feaec3908032904bc211c2274f`.

Stage used the exact accepted active hash; physical staged verification passed:

```text
staged_bytes=222416 staged_sha256=deace1139480868e8f148f73c51de1b3bc5cce244ee7f25b12215704f0806811
active_slot_changed=false
```

Commit used that hash and returned:

```text
commit=verified active_sha256=deace1139480868e8f148f73c51de1b3bc5cce244ee7f25b12215704f0806811
bridge_state=3 error=0 total_length=222416 next_packet=3476 payload_crc=0x6db71d7d
```

## Next action

One normal power cycle, no buttons or SD removal. Before any flash-page
request: confirm changed enumeration, idle bridge, fresh active-envelope hash
and monitor health. Run the pinned release client's `flash-dump <new-path>
--confirm-flash-page-firmware`, preserving stdout/stderr. Do not use the old
FLS1 collector or unsupported snapshot commands. On FRS1 rejection, preserve
status/capacity, check health and stop without retry or relaxed guards.
On success require full 524288-byte size/hash, compare known Main/Recovery
secondary ranges, then obtain a repeat dump. Neither successful acquisition
nor erased-looking bytes grants permission to overwrite a sector.

No runtime, audio-load, recovery or Phase 6 completion is claimed here.
