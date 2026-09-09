# Read-only task snapshot installation

2026-08-30: committed through the native USB bridge with full physical
readback verified. **Normal reboot and execution validation pending.** No
command 0x28 was sent to the still-running audio-ring firmware.

Preflight: bridge idle/error zero; ALSA playback and capture both Stop.
Fresh active backup matched the accepted audio-ring envelope SHA:
`edb4097daeb5f90f88afee2adddf9262359fe52ed14bcc107ed783179d87d148`.
Backup is `phase6/task-snapshot-fit-v1/preinstall-active-envelope.bin`.
Validated rollback extraction is `rollback-image-00-decoded.bin`, 221852
bytes, SHA `d2825e662434142c5b0f91805bc116e4429766d55f345776bc68676b9de7b94f`.
Both outer/inner CRCs passed; no SD-card swapping is needed for this backup.

Candidate decoded image SHA:
`09fa0b69479f3ae2982b83a69d4a19153071148bbeaaba2573675a39435864fa`.
Release Rust client SHA:
`cd54a672a0205cdf88491d7bfae7c9eb5e7a2dd506e6b9d0d77b81b045682a26`.
See PHASE6-USB-DSP-TASK-CONTEXT.md for deterministic builds, C guards,
49 Rust tests, static reads, preserved protected images and placement.

Executed with `target/release/line6-tt` (all exited zero):

```text
--allow-recovery-state-change bridge-stage <candidate-1/image-00-decoded.bin>
  --confirm-active-sha256 edb4097daeb5f90f88afee2adddf9262359fe52ed14bcc107ed783179d87d148
staged_bytes=222432 staged_sha256=966dcb8f94ad21895b15adf9f15ea64b19f1b19253911a4b6beef2e273d83ea4
active_slot_changed=false

--allow-recovery-state-change bridge-commit
  --confirm-staged-sha256 966dcb8f94ad21895b15adf9f15ea64b19f1b19253911a4b6beef2e273d83ea4
commit=verified active_sha256=966dcb8f94ad21895b15adf9f15ea64b19f1b19253911a4b6beef2e273d83ea4

bridge-status
bridge_state=3 error=0 total_length=222432 next_packet=3476 payload_crc=0x01ec5dda
```

Only MainCode storage changed. Runtime is not inferred from commit. No
software reset, task mutation, DSP operation or recording was performed.
Next physical action: one normal power cycle, no buttons held. Then verify
idle bridge and exact active-envelope hash before invoking task-snapshot;
preserve raw output and apply the bounded offline task decoder. CONTROL,
current task, task-list consistency, audio and recovery acceptance remain
unproven for this build until observed. This is not Phase 6 completion.

## Pre-reboot follow-up

A subsequent read-only check still found USB bus 1 address 88 and bridge
state 3 with the exact committed transaction values above. No evidence of
reboot was present, so command 0x28 was not attempted.

Independent work added strict native-transcript parsing to
`tools/decode_task_snapshot.py`: it requires all 16 unique ordered task rows
and both metadata records, preserves raw data and table SHA, and reports
structural inconsistencies without discarding the observation. Eight tests
pass, including missing/duplicate/extra rows and changing metadata. Equal
before/after metadata does not imply an atomic table. Offline use:

```sh
python3 tools/decode_task_snapshot.py evidence/derived/l6ia/image-00-decoded.bin <saved-task-snapshot-output>
```

The script reads files only and prints JSON; it never opens USB or records
audio. Live validation remains pending the requested normal power cycle.

## First live validation after observed reboot

Subsequent checks found bridge idle and USB bus 1 address **89** (previously
88). A fresh physical backup, `task-snapshot-fit-v1/postboot-active-envelope.bin`,
matched the installed envelope SHA `966dcb8f94ad21895b15adf9f15ea64b19f1b19253911a4b6beef2e273d83ea4`.
Only then was `task-snapshot` invoked. It returned all pages successfully;
raw stdout is transcribed in `first-live-task-snapshot.txt` in that directory.

Both metadata observations: CONTROL=2, current index=4, head=0x100077f8.
The bounded decoder accepts the complete 13-node chain in order
`4,8,9,1,3,5,6,2,10,12,7,11,0`; slots 13–15 have allocation bit clear.
Reconstructed table SHA:
`225d673cd4cf4f95938bb3662503fba0e36c94312a0d7e470dce9abbfbb9d6e1`.
No list pointer was followed outside the copied table.

Entry/stack-end observations identify EP0 task 4 (entry 0x10012801,
stack end 0x10004e6c), USB helper task 5 (0x1000b711/0x10005944),
queue worker task 6 (0x100095d9/0x10000c9c), and DSP reply task 9
(0x10083031/0x10003f60), consistent with static registration evidence.
Task 9's raw wait pointer is 0x10003f88: stream 0x10003f7c plus 0xc,
consistent with the previously decoded receive wait selector. Task 6's
wait pointer 0x10000ca8 is queue owner 0x10000c9c plus 0xc. Neither pointer
was dereferenced, and consistency is not proof of an indefinite wait.

Post-snapshot health: CPUID 0x412fc231, AIRCR 0xfa050000, SHCSR/IPSR zero.
Both audio-ring pages showed expected capacities/pointers and zero counters/
errors; bridge remained idle/error zero. No recording or DSP command occurred.
This establishes live command availability and one structurally valid stopped
task observation. It does not establish audio stability under load, recovery,
safe mutex calls, task-slot reuse, or completion of Phase 6.
