# DSP TX snapshot installation

2026-08-30: committed and physically read-back verified. **Normal reboot
and runtime validation pending.** Command 0x29 has not been sent.

Two durable builds and TMF packages under
`evidence/derived/firmware/phase6/dsp-tx-snapshot-v1/` compare identical.
Builder checks passed for both inner CRCs, element-aware startup exclusion,
unchanged later resident elements, exact secondary payload, and protected
images 1–9. Payload is 3,268 bytes with 32 bytes of audited headroom.

- TMF SHA: `5f6fc6ce3e44035334a42ea0de1a099edbfd3a88ee31937b659e4673efb834e0`
- Decoded SHA: `a7624e0725c9311254d00f54088350aec38a4b39e76be5d4aaa891b0b91e8c8a`
- Hook SHA (unchanged): `420a6e56928fc9e10af8ba3ac901a86b81b6eff494d5682bc82c933c62657d31`
- Release client SHA: `24914f41bf1dd6687d7083d44e437182aed48bf6bcc84a50e25a4546d7ab8121`

Linked inspection: wrapper uses 8 bytes; bridge frame 80 bytes; the fixed
snapshot path has no helper call. Its loop reads exactly 32 bytes after
the setup/phase checks. Shared CRC uses a 16-byte frame; monitor frame is
40 bytes. Bridge and monitor are sequential wrapper calls, not nested.
No stack/mailbox allocation or second-bank relocation was introduced.

Preflight found USB bus 1 address 89, bridge idle/error zero, TT ALSA
playback and capture stopped. Fresh `preinstall-active-envelope.bin`
matched accepted task-snapshot SHA
`966dcb8f94ad21895b15adf9f15ea64b19f1b19253911a4b6beef2e273d83ea4`.
Offline validated extraction produced `rollback-image-00-decoded.bin`,
221,920 bytes, SHA
`09fa0b69479f3ae2982b83a69d4a19153071148bbeaaba2573675a39435864fa`.

Executed native stage with the exact prior active SHA; result:
`staged_bytes=222416`,
`staged_sha256=e939fbf13486c5c61dfdc046b97f138e7a85652a9acd47972e885db79986a196`,
`active_slot_changed=false`.
Commit with that staged hash returned `commit=verified` and the same
physical active SHA. Subsequent status:
`bridge_state=3 error=0 total_length=222416 next_packet=3476 payload_crc=0x57cdb29c`.

Only MainCode storage changed. Runtime is still the previously booted
image until a normal restart is confirmed. Do not use the unchanged build
string as candidate identity. After one normal power cycle, verify idle
bridge and active envelope, then collect DTX1 plus monitor health/audio-ring
checks. No software reset, recording, DSP submission or phase completion
was claimed. Full audio/recovery acceptance is still pending for this build.

## Pre-reboot follow-up

A later read-only check still found USB bus 1 address 89 and bridge state 3,
error zero, total 222416, packet 3476, CRC 0x57cdb29c. There is no confirmed
restart; command 0x29 remains unsent. This is an observation, not a live
process wait or a successful runtime check.

Independent work added strict native-output parsing to
`tools/decode_dsp_tx_ring.py`. It accepts exactly one eight-word snapshot,
computes the raw metadata SHA, preserves inconsistent observations, and
withholds plausible free capacity when invariants fail. Eight tests pass,
including counter wrap, in-flight versus released bytes, malformed/truncated
output, and raw retention. Offline usage:

```sh
python3 tools/decode_dsp_tx_ring.py <saved-dsp-tx-snapshot-output>
```

This parser reads files only and neither records audio nor accesses USB.

## Independent CRC check while restart remains pending

The next read-only status still showed bus 1/address 89 and the same
committed transaction. No new command was sent. Independent host verification
now compiles `firmware/tt-crc32.c` as a temporary shared library and compares
the actual C result against Python zlib, rather than against another call
to itself. All three `test_firmware_crc32.py` tests pass: standard CRC-32
vectors, 75 lengths through 32,768 bytes with four initial states, and
incremental updates at seven block sizes including 511/512/513-byte sector
boundaries. This supports arithmetic compatibility; it is not an ARM ABI
or runtime stability test and does not replace the pending reboot gate.

## Guarded postboot collector

`tools/validate_dsp_tx_boot.py` now pins the release-client SHA, rejects the
pre-install bus/address (1/89), requires exact boot-idle bridge status,
backs up and checks the exact active-envelope hash, and checks enumeration
stability before attempting DTX1. It then collects DTX1 and health/ring
responses without opening PCM or invoking a reset/write command. Raw command
outputs and errors are saved in an exclusive report directory. Successful
collection is not health/audio acceptance; the report explicitly leaves
audio acceptance false and must be reviewed.

Two guard tests pass. Executing it against the current TT stopped at the
pre-reboot enumeration guard, as intended. Durable report:
`dsp-tx-snapshot-v1/boot-check-01/report.json`. Only bridge-status was sent;
no backup or new snapshot command was reached. Use a fresh output directory
after reboot rather than overwriting this failed-preflight evidence.

## First successful postboot observation

2026-08-30 22:33 UTC: TT briefly disappeared, then enumerated at bus 1
address 90. User confirmed the reboot. Idle bridge and monitor health were
checked before running the guarded collector. Durable evidence:
`dsp-tx-snapshot-v1/boot-check-02/report.json` and its freshly read
`active-envelope.bin`. The backup SHA equals the committed candidate
`e939fbf13486c5c61dfdc046b97f138e7a85652a9acd47972e885db79986a196`.

The first command 0x29 succeeded with raw words:

```text
10008a0c 00000200 0000001c 0000001c
00034e1c 00034e1c 00034e1c 00034e1c
```

Storage and capacity match the statically recovered TX ring. Dispatch,
release, reservation and publication counters are equal (0x34e1c), and
both cursors are 0x1c, matching the counters modulo 512. Thus queued,
in-flight and unpublished counts are zero and plausible free capacity is
512 bytes **at this non-atomic observation**. This does not reserve capacity
or authorize another producer; it also is not DSP request acknowledgement.

Both architectural checks returned CPUID 0x412fc231, AIRCR 0xfa050000,
SHCSR/IPSR zero. Playback and capture ring pages had expected storage and
capacity, zero occupancy/counters/errors. Bridge remained idle with no
errors; enumeration remained stable. No PCM was opened, no audio recorded,
and no DSP operation sent. This establishes the first bounded runtime read
and post-read health check, not audio-load stability, recovery validation,
clean-guitar acceptance or Phase 6 completion.

## Short idle differential baseline

`tools/observe_dsp_tx.py` collected five snapshots separated by 250 ms
without opening PCM or sending DSP operations. It pins the audited client,
requires the already validated USB epoch (1/90), checks idle bridge before
and after, retains command stdout/stderr, and checks enumeration stability.
Report: `dsp-tx-snapshot-v1/idle-observation-01.json`.

All five observations matched the first postboot metadata exactly, including
all four counters at 216604 (0x34e1c). All adjacent modulo-32-bit deltas
were zero. Both ALSA streams were stopped; final CPUID/AIRCR and zero
SHCSR/IPSR matched the accepted observation, with bridge idle/error zero.
This gives a short no-stimulus baseline for differential work. It does not
prove no background traffic at other times, no queue resets between samples,
exclusive producer ownership, or long-term stability. A controlled stock
tone change with before/after observations is still needed to correlate
counter movement with control traffic; no such change was applied here.
