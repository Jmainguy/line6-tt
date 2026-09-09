# USB / DSP task execution context

Scope: offline inspection of the pinned image-0 element-map Ghidra project;
no task creation, mutex call, DSP request, or firmware installation. This
narrows the asynchronous DSP design, not a passed Phase 6/8 gate.

## Fixed scheduler storage

Raw `task-accessor-instructions.txt` proves:

- `0x10016828` reads the task-list head at `0x10000060`.
- `0x10016834` returns `0x10007748 + 0x2c * [0x10007744]`.
- Registration `0x10009328` searches exactly 16 records of stride 44,
  testing flags at +0x10; it returns -1 when no slot is free.
- The table's resulting half-open range is `0x10007748..0x10007a08`.
- `0x10016744` rebuilds the linked list from allocated table slots, ordered
  by the unsigned field at +0x18. Link is +0x28. No need to assume an
  arbitrarily large task pool when designing a bounded decoder.

These are static addresses, not authorization to read arbitrary RAM. A
future snapshot can copy exactly 704 table bytes plus fixed head/current
fields. Offline decoding must validate slot alignment, index bounds and a
maximum of 16 unique links. Stack, wait-object, entry and userdata pointers
must remain numbers, not followed. A structurally valid non-atomic snapshot
does not prove that the live list stayed unchanged during collection.

## Startup reservation and idle fallback (2026-08-30)

The 704-byte range above contains regular tasks, not all scheduler storage.
`task-storage-startup-instructions.txt` resolves the extra record:

- Startup `0x100094e6..100094ee` stores `0x10007a08` at
  `0x10000000`, then subtracts `0x2c0` to obtain regular base `0x10007748`.
- `0x10009512..1000951e` initializes IDs and flags for **17** records.
  Record 16 occupies `0x10007a08..0x10007a34` (half-open).
- It fills the 80-byte stack `0x10000010..0x10000060`, then constructs
  record 16 with entry `0x100091a7`. The entry's raw `fe e7` is a
  self-branch. Constructor `0x10009222` builds its initial stack frame and
  marks the record allocated. These bytes are reserved, not free memory.
- Registration and list rebuilding still cover only the 16 regular slots.
  `task-idle-fallback-instructions.txt` proves that `0x100167ec` searches
  the regular list for a ready task; if exhausted, `0x10016818` selects
  index 16, calculates its record address and stores that current index.

Thus current-index 16 is meaningful in stock scheduling, but the installed
USB snapshot does **not** include its record. The offline decoder retains
such an observation as raw data with a decode error; it must not claim that
16 is impossible globally or follow it beyond the supplied 704 bytes.
Normal EP0 collection has so far observed index 4, not the idle context.
The decoder now reports the hash-pinned idle reservation separately while
preserving the wire protocol and fixed-copy bounds. No firmware update or
new live read was needed for this correction.

Evidence: `task-idle-construction-instructions.txt`,
`task-scheduling-idle-instructions.txt`, `task-idle-fallback.txt`, and
`task-idle-fallback-instructions.txt`, all under
`evidence/derived/firmware/phase6/`, alongside the startup dump.
This closes the apparent seventeenth-slot ambiguity; it establishes neither
a heap nor additional usable executable RAM. The installed payload still
has only 16 bytes of audited executable headroom.

Validation: all nine `test_decode_task_snapshot.py` tests pass, including
idle-address/stack geometry, unchanged 704-byte extent, and rejection of
out-of-snapshot index 16. Re-decoding the saved first live task snapshot
still succeeds with current task 4 and unchanged raw table hash
`225d673cd4cf4f95938bb3662503fba0e36c94312a0d7e470dce9abbfbb9d6e1`.
No device traffic was sent for this offline validation.

## Mode and scheduling

`task-switch-instructions.txt` shows startup writing CONTROL=0 at
0x10009040, setting PSP at 0x100090ec, and writing CONTROL=2 at
0x10009104 before restoring the task stack. This explains why a stock task
can pass the CONTROL-based mutex predicate. It does not measure CONTROL
inside the installed hook or prove all later context changes.

The four wrappers at 0x10009260, 0x10009274, 0x10009288 and 0x1000929c
all write 0x10000000 to 0xe000ed04, execute ISB and return. They request
scheduling; they are not four distinct timeout/cancellation implementations.
Waiting behavior comes from surrounding task flags and synchronization
objects. In particular, a host USB timeout cannot be treated as task cleanup.

## Distinct stock tasks

Registration callsites and literal bytes resolve these entries (Thumb bit
removed from code addresses):

| Registration | Entry | Stack base / bytes | Scheduling field |
| --- | --- | --- | --- |
| 0x1000ba10 | 0x1000b710 | 0x10005744 / 0x200 | 0x28 |
| 0x10013000 | 0x10012800 | 0x10004b6c / 0x300 | 0x50 |
| 0x100833fc | 0x10083030 | 0x10003b60 / 0x400 | 0x4b |

Do not label runtime task indices from registration order: indices are
allocated dynamically and have not been sampled here.

The first task waits on the USB object's +0x150 companion's +0xa8
notification, checks +0xa5 and calls 0x1000bb4c. It is **not** the EP0
setup-packet processing loop.

The second task, 0x10012800, waits for an event and processes EP0 phases.
Its setup path classifies vendor requests and invokes the callback stored
at `[usb_object+0x150]+0x34`; subsequent phases invoke that callback too.
Thus vendor processing is synchronous within this task: a callback that
does not return prevents this loop from processing the next control event.
The raw vendor classification is preserved separately; the full decompile
preserves the indirect calls. Binding this callback pointer to the custom
hook should be retained explicitly in any next candidate's static audit.

The third task, 0x10083030, sets context+0xc to 1 and repeatedly calls
0x10082f78 with context+8, the previously traced DSP reply dispatcher.
A negative return enters IRQ-disable/breakpoint/infinite-loop handling.
It is a separate registered task from EP0: the current evidence does not
support a claim that EP0 and DSP reply processing necessarily share a task.

## Consequence for the next implementation

The request submission path must return to EP0 without waiting for a DSP
reply. A candidate architecture is a single owned mailbox consumed by a
separate task, with later USB status polling. **Do not put a synchronous
request-and-wait inside the DSP reply task itself**: its dispatcher must
keep running to deliver completions.

This is not yet an installable handoff. Before implementing it, establish
an available task slot, independent stack/mailbox storage, registration
and startup timing, bounded transport submission, result ownership and
late-reply handling. Existing stock stacks are not spare space. The current
bridge payload has only 84 bytes of executable headroom; moving code or
adding state requires a fresh placement proof, not relaxing the linker gate.
Alternatively, a proven nonblocking transport state machine could avoid a
new task, but the present blocking stock calls do not provide that proof.

Evidence under `evidence/derived/firmware/phase6/`:
`task-registration-instructions.txt`, `task-registration.txt`,
`task-registration-callers.txt`, `task-list-insertion.txt`,
`task-accessor-instructions.txt`, `scheduler-entry-instructions.txt`,
`task-switch-instructions.txt`, `usb-task-literals.txt`,
`ep0-task-literals.txt`, `dsp-task-literals.txt`,
`usb-dsp-task-bodies.txt`, `ep0-vendor-dispatch-instructions.txt`,
`dsp-task-body-instructions.txt`.

## Offline task-table decoder

`tools/decode_task_snapshot.py` now accepts the hash-pinned stock image,
an exact 704-byte supplied table, a supplied head and current index. It
extracts the table/head/index addresses from the audited firmware literals
and cross-checks the table base against the allocator literal. It traverses
only the 16 aligned slots within the supplied copy, rejecting cycles,
out-of-table links, allocation/list disagreement and invalid current slots.
Raw records are retained; stack, entry, userdata and wait pointers are never
followed. Their values do not establish object lifetime or task liveness.

Five tests pass, covering the complete 16-slot chain, known geometry,
arbitrary retained wait pointers, bad links, cycles, allocation mismatch,
current-index validation, exact length and source hash rejection. A
non-atomic copy may legitimately be rejected during scheduler mutations.
Unallocated slots do not authorize reuse. No live snapshot command has yet
been installed, so this adds offline decoding evidence only; Phase 6 still
requires its known-state live observation.

## First firmware fit experiment — not installable

An opt-in `PHASE6_TASK_SNAPSHOT_EXPERIMENT` branch in the bridge defines
command 0x28, vendor IN request 0x69, phase 1, exact length 52. Pages 0–15
return TSK1, page number and exactly eleven words from one fixed task slot.
Page 16 returns CONTROL, current task index, list head and eight zero words.
No source pointer comes from USB or from the contents of task RAM.

Host C tests cover all 17 pages, guard bytes, all invalid 16-bit page/length
values, all request types, wrong phase/request and unchanged bridge state.
They pass. The ARM opt-in link fails the existing SRAM assertion: map end
0x10018024, payload 0xd08 (3336) bytes, **36 bytes beyond 0x10018000**.
No assertion was weakened and no loadable candidate was produced or installed.
The experiment remains excluded from default firmware compilation. The
default full build and host tests pass with a 3216-byte payload, SHA-256
`826c1873d739df4dc0cac53d597b200b4d449a8a390713ade42315176e1043ed`.

Next work is bounded code sharing or optimization followed by repeated
builds, complete static diff/stack analysis and a native host command. Host
tests substitute task values and therefore do not prove the ARM fixed loads
or CONTROL instruction; those still need linked-instruction verification.

### Fit refinement (still rejected)

The disabled prototype now uses 52-byte replies for task pages 0–15 and a
20-byte reply for metadata page 16. Metadata retains CONTROL, current index
and head; only eight unused padding words were removed. Task records are
copied as 44 volatile SRAM bytes, with the same explicit non-atomic status.
Byte reads can tear individual words; this is diagnostic evidence only,
never a basis for authorizing synchronization or writes.

This reduces the opt-in payload to 3304 bytes, ending at 0x10018004: four
bytes beyond the unchanged limit. The link still fails and the experiment
remains disabled. Host tests were updated to enforce both exact lengths,
including all other 16-bit lengths for page 16 and guard bytes immediately
after each reply. The full default build/host tests and five task-decoder
tests pass. Native-client integration and static linked-code review remain
pending; this is not an installable candidate or a completed live gate.

### Successful payload fit — still offline

Replacing three separate setup-field comparisons with the equivalent exact
32-bit setup0 comparison (`0x002869c0`) allows the compiler to reduce the
guard code. The opt-in payload now links at 3284 bytes (0xcd4), ending at
0x10017ff0 with 16 bytes of headroom. No address limit or request predicate
was weakened. Two independently compiled payloads compare byte-identical:
SHA-256 `acc73bfc6b6eba94adc05e6986af4ccfbbc0875afa697301c00710a10cd8b9b8`.
Hook SHA stays `420a6e56928fc9e10af8ba3ac901a86b81b6eff494d5682bc82c933c62657d31`.

Reproduce using `TT_TASK_SNAPSHOT_EXPERIMENT=1` and a separate absolute
`TT_BRIDGE_BUILD_DIR` with `tools/build_phase6_slot_bridge.sh`. Evidence is
under `phase6/task-snapshot-fit-v1/build-1` and `build-2`. Both full builds
run the C request/guard tests and reject unpackaged data sections. The
default build remains 3216 bytes and excludes the new command.

Linked inspection: 0x1001758c..92 checks exact setup0 and phase; 0x1001760e
through 1c enforces 52/20 lengths and pages <=16 before any snapshot read.
The metadata path uses MRS CONTROL and the two fixed word loads. The task
path begins at 0x100176be and performs the fixed 44-byte copy. The bridge
frame remains 80 bytes (36-byte register push plus 44-byte local frame),
excluding its existing 8-byte wrapper. New snapshot paths make no helper
calls or writes outside the response and actual-length outputs.

This passes payload fit/reproducibility and host guard tests, not the full
candidate or live gate. Native client integration, full-image integrity/diff
verification, rollback packaging and known-state live validation remain.
No image was installed and no command 0x28 was sent to the TT.

### Native client and full-container build

Rust `task-snapshot` now reads metadata page 16, all 16 task records, then
metadata again, with a two-second timeout per transfer. It validates exact
reply lengths, TSK1 and the echoed page, retains raw words, and explicitly
reports non-atomic / no task-creation authorization. Before/after metadata
is evidence for detecting some changes, not an atomicity guarantee. The
command does not call any DSP service or traverse pointers. No invocation
against the TT has occurred; help output only was checked.

All 49 Rust tests, strict all-target Clippy and release build pass. The new
test covers all 17 valid pages, every truncated length, oversized replies,
corruption of every header byte and all invalid 16-bit page values.

Full candidate packaging was run separately twice under
`task-snapshot-fit-v1/candidate-1` and `candidate-2`. TMF files compare equal:
`5bc610e99d1c4288e727255bb5357628c0ad1028f7073db85eaa1ffa22602be9`.
Decoded MainCode SHA:
`09fa0b69479f3ae2982b83a69d4a19153071148bbeaaba2573675a39435864fa`.
The builder verifies image checksums, element placement, unchanged secondary
payload and protected images 1–9. The stock identity string remains shared
with previous candidates, so deployment must use exact image hashes, not
build-ID equality alone. Preinstall active backup, rollback extraction,
physical readback, reboot and live validation remain pending.
