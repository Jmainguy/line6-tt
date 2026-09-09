# Combined stale software-event route — 2026-08-31

The retained reader profile now has an opt-in real stale software-event
handler instead of the `0x10001081` placeholder:

```sh
TT_REPLY_COUNT_GUARD=1 TT_STALE_SOFTWARE_ROUTE=1 bash tools/build_ahb_state_probe.sh --with-live-diagnostics-reset-lease
```

The successful full build is `/tmp/tt-ahb-state-probe.3WKUsK`. Guard code
occupies 220 bytes at `0x1402d004`, ending before metadata observer `0x1402d100`.
The current 60-byte stale route occupies `0x1402efb8`, after the finish resolver
and before status capture `0x1402f000`. The linker checks upper bounds
and section overlaps. The task loop resolves to the real stale entry through
a generated Thumb long-branch thunk; no stock audio buffer is relocated.

The reused handler retires only stale software event codes 4..7 under the
existing privilege/task/mask, epoch and matching-private-claim checks.
It preserves queued completion/cancellation events, rejects codes 1..3,
and resumes the task loop on success. Rejection reaches the still-unresolved
fault destination. This is not DMA cancellation or generic fault recovery.

`tools/check_combined_stale_route.py` resolves addresses from the linked ELF,
extracts the actual sections and executes all 56 event/fault combinations.
The successful full build passed all 56 cases; isolated tests also passed 56.
Guest writes are checked to remain in stack, admitted active claim and private
record. Mailbox poison and queued event state remain unchanged.

Artifacts:

- Route SHA256: `2bd4c66f7ac2e2e4c1da20012b3aec81ea081621e2405fe1331c416ddfee6d96`
- Guard SHA256: `eea8011735977049849eee47bbda81daadc4815b04c286a005347e9a4a41d1f9`

An initial section ordering produced negative ELF file offsets and was fixed
with explicit load addresses and later section placement. A subsequent export
run was interrupted by editing its running shell script; the final clean run
above completed and was independently exercised. No full-profile two-build
determinism or hardware acceptance is claimed by this checkpoint.

Remaining installation blockers include the fault handler, cancellation
terminal provenance, complete task deployment/stack proof and live admission
requirements. This profile is not packaged or installed. No TT USB command,
firmware write, audio change or reset occurred.
