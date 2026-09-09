# Phase 10 USB editor and preset librarian

The requested Linux USB surface is full AMPLIFi Remote parity, not only the
v13 agent's closed 23-control allowlist. The supplied Android application
confirms two distinct device services:

- `ToneMatchEditor`: live model, parameter and edit-buffer operations;
- `ToneMatchLibrarian`: device preset-bank enumeration and file transfer.

The public implementation target is USB only. Bluetooth is a protocol oracle
and compatibility reference, not a required runtime transport.

## Recovered librarian RPC surface

Instruction-level calls to
`ToneMatchLibrarian_Remote::DoCommandCommon` establish this command table:

| ID | Operation | Request body |
|---:|---|---|
| 1 | version | empty |
| 2 | symbol-table size | empty |
| 3 | symbol table | empty |
| 4 | symbol-table CRC handshake | CRC32 |
| 5 | preset count | empty |
| 6 | preset name | u32 index |
| 7 | preset UUID | u32 index |
| 8 | preset checksum | u32 index |
| 9 | move preset | u32 source, u32 destination |
| 10 | preset-file size | u32 index |
| 11 | download preset file | u32 index; bytes use a separate stream |
| 12 | upload preset file | u32 index, u32 size; bytes use a separate stream |
| 13 | activate hardware preset | u32 index |
| 14 | combined preset info | u32 index |

Recovered response bodies are typed and strictly bounded:

| Operation | Response body |
|---|---|
| version, symbol-table size, preset count | `u32 value` |
| handshake, move, upload, activate | `i32 result` |
| name | `i32 result, u32 length, byte[length] name` (maximum 68) |
| UUID | `i32 result, u64 UUID` |
| checksum, file size | `i32 result, u32 value` |
| combined info | `i32 result, u64 UUID, u32 checksum, u32 file_size, u32 name_length, byte[] name` |

The combined layout follows both the TT handler's stack construction and the
Android client's field reads. Preset files remain capped at 65,536 bytes by the
host even though observed factory presets are much smaller.

Before any downloaded or candidate file can enter a backup or upload path, the
offline validator requires valid UTF-8 JSON, schema `L6Preset`, format version
5, TT device ID `0x00200002`, a name within the firmware's 68-byte bound, and
all twelve expected TT tone groups with no unknown group. It also reports the
exact byte length and SHA-256; validation never canonicalizes or rewrites the
original bytes.

A complete bank backup uses manifest format `line6-tt-bank-backup-v1`. Its
verifier requires canonical `preset-NNN.json` filenames, unique contiguous
indices, exact byte counts and lowercase SHA-256 values, bounded hardware and
JSON names, TT identity, and successful validation of every referenced preset.
Unknown manifest fields and path traversal are rejected. A partially acquired
directory cannot pass because the manifest count and every index must be
present.

`librarian-backup DIRECTORY` is the read-only acquisition path. It reads the
reported count, command-14 metadata, and command-11 bytes for every index into
memory; validates all files before creating the destination; then creates the
new directory, writes and fsyncs each preset, writes the manifest last, fsyncs
it and the directory, and runs the independent verifier. The command never
reuses an existing directory. Ring reads may concatenate bounded nonzero short
transfers here; the firmware-update transport retains its stricter Windows-
matching short-read rejection.

Every request begins with little-endian command ID and synchronous message
type 1. The generic Android client can select command 15 from the
`SetPresetFile` boolean, but the pinned TT 2.61 handler bounds its switch at
14 and rejects command 15. Upload-and-activate on this TT must therefore be a
verified command-12 transaction followed by command 13. Commands 11 and 12
transfer the file through a separate `IDevicePort` stream after their fixed
command/result frames. `src/librarian.rs` keeps the command and payload
separate so an accidental concatenated EP0 frame cannot be produced.

The stock request-`0x68` adapter is a ring-backed stream and can return fewer
bytes than requested when only part of a response is currently available. A
live command-1 probe requested the eight-byte envelope and immediately received
four bytes. Its continuation was attempted only after a rebuild exceeding the
service's five-second transaction timeout, so the later empty read does not
show that framing was absent. The corrected host consumes the firmware's exact
scalar producer boundaries without delay: four-byte synchronous type, four-byte
body length, then four-byte value. Variable-sized and split-stream operations
remain disabled until their field boundaries are established the same way.

## Ordered implementation gate

The normal MainCode request-`0x68` thunk already targets librarian handler
`0x14010dec`; the permanent volatile-agent loader uses the separate request
`0x69`.  Therefore a v14 mailbox is not a prerequisite for small librarian
RPCs.  It remains a possible bounded adapter for large split-stream transfers
or for exposing the adjacent editor handler concurrently.

1. Prove read-only librarian version and preset count over the stock `0x68`
   route, without changing the installed firmware or active agent.
2. Prove read-only editor version, symbol handshake, complete slot/model state,
   preset count, names, UUIDs, checksums, sizes and downloads.
3. Validate every downloaded preset against the recovered preset-file parser
   and preserve a complete bank backup plus hashes.
4. Permit live edit/model changes only with first-original journals and exact
   readback/restore.
5. Permit bank upload/move/name changes only after durable original-file backup,
   checksum readback and automatic restoration are proven.
6. Live-accept CLI operations and then build the ergonomic editor UI above the
   same typed Rust library.

The existing v13 controls remain useful and live-proven, but they are an MVP,
not completion of this USB-editor requirement.

The reusable host-to-agent transport needed for arbitrary editor values and
preset upload is specified and built in `PHASE10-AGENT-LOADER-V2.md`. It remains
behind the firmware installation/live-acceptance gate; the current v1 loader
continues to fail closed for command OUT.

## V14 read-only mailbox

The dedicated librarian agent is 1,908 bytes. It calls the
resident TT 2.61 combined-info helper at Thumb `0x14011189` and exposes only
read-only metadata. A fixed 32-byte `LBRQ` OUT request contains protocol
version, nonzero transaction ID, operation, bounded bank index, explicit
offset/length, and CRC32. `LBRS` responses repeat the transaction and exact
offset, carry the total object length, at most 32 bytes of payload, and their
own CRC32. Because reads do not advance an implicit cursor, retransmitting the
same request or response is idempotent; stale transaction IDs and mismatched
offsets fail in the Rust decoder.

The combined metadata object is the firmware's exact result/UUID/checksum/file
size/name layout and may be collected in multiple explicit-offset chunks.
Preset-file chunk operation 2 reads the already-proven working-preset object
store at SD sector `0x4a001`. For each chunk it validates both 1,024-byte
directory copies with the stock CRC32, requires their selected eight-byte
entry to match exactly, enforces the 4,096-byte object limit and complete
512-KiB store boundary, reads at most 32 requested bytes, then revalidates the
directory and selected entry. The operation accepts no sector or raw address
from the host. No upload, move, activation, or tone mutation exists in this
agent.

Two independent ARM builds are byte-identical at SHA-256
`f9eccc16943a77926be34b22b61b7970ce2942b448cb5fb49111cf4dd9e22389`,
contain no relocations, and fit wholly in the volatile agent window. The native
host test proves exact metadata layout, CRC rejection, transaction binding,
and byte-identical retry behavior. It cannot run on the current v1 loader
because submitting its request requires loader-v2 command OUT.

`librarian-agent-info INDEX` is the corresponding live client. It first
requires the exact v14 capability record, obtains the fixed 24-byte metadata
prefix, learns the bounded total, and then assembles remaining 32-byte chunks.
Every chunk must retain the same transaction and total and return the exact
requested offset and length before the completed object enters the existing
strict `PresetInfo` parser.

`librarian-agent-download INDEX OUTPUT` brackets an exact raw-object download
with two complete metadata reads, requires those metadata records to remain
identical, rechecks the reported size on every chunk, and creates the output
file exclusively only after acquisition succeeds. It reports both SHA-256 and
the firmware checksum without assuming those algorithms are equivalent. The
raw working-store encoding is intentionally preserved; it is not mislabeled as
the app's JSON import format.

`librarian-agent-backup DIRECTORY` acquires metadata and raw bytes for all 100
indices into memory before creating the destination. Each object is bracketed
by identical metadata reads. The distinct `line6-tt-working-bank-v1` manifest
uses canonical `.bin` filenames and records size, SHA-256, hardware name, UUID,
and the firmware's checksum. The writer refuses existing destinations, fsyncs
every object, writes the manifest last, fsyncs the directory, and independently
reverifies every size and hash. `librarian-verify-raw-bank` performs that
verification without USB access. A partial directory cannot pass because the
manifest requires exactly 100 contiguous entries.

`librarian-decode-raw INPUT [--output REPORT]` provides a deliberately
non-semantic inspection layer for those `.bin` objects. It recognizes only the
recovered stored-record framing: a little-endian 32-bit stored key and 16-bit
tag, followed by either no payload (tag 0), one raw 32-bit value (tags 1, 2, 3,
and 7), or a bounded length-prefixed byte string (tags 4 and 6). Unknown tags,
truncated fields, empty objects, and objects beyond the 4,096-byte store bound
are rejected. Reports preserve stored keys, tags, byte offsets, payload hex,
and raw integer values. They explicitly report that symbol remapping and
nesting validation were not performed and that replay is not authorized. This
does not convert the hardware record stream into the app's `L6Preset` JSON.

With `--validate-structure`, the same command additionally enforces the
recovered section, object, model, and counted-property grammar. It rejects
control records inside property blocks, misplaced models, unmatched or
unfinished objects/sections, and nesting beyond 16 levels. The report records
parent indices, stored object/model symbols, property-record offsets, and flat
metadata offsets without converting stored symbols to runtime IDs. This gate
passed all 100 historical presets and reconstructed the independently recorded
1,400 objects with exact per-preset object-count parity. Structural validation
sets `nesting_validated=true`; symbol remapping and replay authorization remain
false.

The optional `--symbol-map MAP --firmware-catalog CATALOG` pair applies only
the hash-pinned TT 2.61 saved mapping. The host requires the recovered object
hash and exact geometry/version/counts, binds the catalog bytes to the map's
SHA-256, validates every catalog string CRC, requires all 953 stored entries
in order, and requires a unique complete mapping of all 944 runtime symbols.
It annotates only values with tag 7 and records inside an explicit counted
property block, matching the recovered firmware roles. Across the saved bank,
all 5,900 property annotations and 3,000 value-symbol annotations match the
independent Python report. Mapping does not change `replay_authorized=false`.

## Live v16 read bridge and serializer gate

Loader v2 is now physically installed and cold-booted with command-OUT feature
bit 0, zero error, and zero last fault. The synchronous v14 agent demonstrated
why resident storage helpers cannot run in the USB interrupt path. V15 moved
the work into a dedicated worker task and proved the asynchronous transport;
v16 corrected metadata construction by invoking the stock checksum, size, and
combined UUID/name helpers in the same order as librarian command 14.

The deterministic 2,684-byte v16 image has SHA-256
`85dc53c39cb60b31572e48b5c361d96b535f1dda7726937fd4d16a70ce7e40ee`,
contains no relocations, and reserves a disjoint worker stack. Its protocol-v2
capability record advertises only asynchronous read features. `SUBMIT` merely
queues a bounded request; the worker performs the storage call; `STATUS` and
`RESPONSE` expose completion; `RETIRE` joins the worker before the loader stops
the volatile image.

This bridge acquired all 100 current working presets (122,211 bytes) over USB.
Every object passed directory and metadata bracketing, strict record decoding,
the pinned TT 2.61 symbol map, and hierarchy validation: 12,708 records, 1,400
objects, 5,900 property symbols, and 3,000 value symbols. All 100 objects are
byte-identical to the independently extracted historical SD-card acquisition.
The worker retired cleanly at loader generation 6 with state/error/fault zero.

`librarian-verify-raw-roundtrip` adds the first write-path prerequisite: strict
decode then re-encode must reproduce every byte, offset, tag, length, integer,
and total size. It passes all 100 live objects. It remains an offline identity
test and explicitly prints `replay_authorized=false`; there is not yet a USB
upload, move, activation, or persistent write command.

## Stock upload path and v17 framing

The command-12 veneer at `0x14011239` resolves to Thumb `0x10086479` in the
hash-pinned TT 2.61 image. That wrapper preserves `(logical index, IDevicePort,
size)`, calls the store receiver at `0x1001602d`, and only on a nonnegative
result tail-calls the normal post-commit preset/UI refresh at `0x10086331`.
The receiver accepts only sentinel or logical indices 0..99, applies the stock
internal `+9` mapping, constructs the object-store input with a 64-byte stream
unit, runs it, and closes it. `verify_phase10_librarian_upload_path.py` pins the
image hash, veneer literal, wrapper, receiver, bounds and call sites.

This makes the intended v17 design a streaming `IDevicePort` adapter around the
stock writer—not a replacement SD allocator. Offline Rust framing is now fixed:
`LBBW` binds protocol, nonzero transaction, index, 1..4096-byte total and whole
payload CRC32; sequential `LBDC` frames bind transaction, explicit offset, a
maximum 40-byte payload and frame CRC32 while remaining within loader v2's
64-byte command-OUT ceiling. The CLI can encode both frame classes but labels
them `replay_authorized=false`. Live upload remains disabled until the volatile
adapter, worker lifecycle, automatic backup/readback and rollback tests pass.

## V17 upload acceptance

V17 implements that streaming source around the stock writer. Its final
4,040-byte ARM image builds identically twice at SHA-256
`f7445723035754cdd9de5c87892da8716b0145fbf2725f768152cb0a9fc903b7`,
has no relocations, ends at `0x200033c8`, and remains below the worker stack at
`0x20003800`. The worker can block in the stock parser while EP0 accepts the
next sequential data frame. It rejects wrong transactions, offsets, CRCs,
oversize chunks and concurrent buffers. A transaction-bound cancel wakes a
starved reader; clear is required before reuse. Retirement also handles the
case where worker creation never succeeded.

The native threaded test covers a 93-byte upload split 40/40/13 across stock
64-byte reads, bad offset and bad CRC refusal, whole-object CRC, explicit
cancellation, transaction clear, worker retirement, and retirement without a
worker. The host `librarian-agent-identity-upload` starts only the exact v17
hash, creates and independently verifies a fresh complete bank before command
12, requires the candidate to equal the selected live object, uploads it,
reads it back, and retires. This passed live for slot 0 (1,212 bytes, SHA-256
`d91ccb3a...a2db7`) with loader fault zero.

`librarian-agent-upload-pulse` adds the different-data rollback gate. After a
second complete 100-slot backup, it wrote the validated slot-1 object into slot
0, read back exact candidate SHA-256 `8e625858...3d8a4`, uploaded the original
slot-0 object, and required its exact bytes and metadata to return. It retired
at generation 2 with zero loader fault; firmware remained 2.61. The accepted
live surface therefore includes verified raw-object upload with automatic
rollback. At that gate, keep-the-change and JSON/app-preset conversion remained
intentionally absent.

## Durable keep-the-change transaction

`librarian-agent-upload-commit` is the first host command allowed to retain a
different raw working-store object. It accepts only the exact v17 image hash
and a structurally valid, losslessly serializable object. Before mutation it
acquires and independently verifies all 100 live slots into a new backup
directory. It then exclusively creates and fsyncs a
`line6-tt-upload-journal-v1` record bound to the firmware version, target slot,
canonical original file, original bytes/UUID/checksum, candidate hash and
absolute backup path.

Journal transitions are atomically replaced and directory-fsynced:
`prepared -> write-started -> candidate-verified -> committed`. Any ordinary
write or readback failure transitions through `restore-started` and requires
the original bytes and metadata to read back exactly before recording
`restored`. A crash can leave a nonterminal journal; after returning the loader
to idle, `librarian-agent-upload-recover` validates the complete backup and
journal binding, restores only that journal's original slot, verifies bytes and
metadata, records `restored`, and retires v17. It refuses `committed` and
already-`restored` journals so an intentional keep cannot be silently undone.

This surface currently uploads native TT 2.61 working-store objects. Semantic
editing and conversion to/from the mobile application's `L6Preset` JSON remain
separate gates; the command does not claim that arbitrary JSON is replayable.

## V18 bank operations and native property editing

The stock paths for librarian command 9 and command 13 are now independently
pinned against the exact TT 2.61 image. Move resolves through veneer
`0x140110f9` to `0x10015d5d`; it bounds both logical indices to 0..99, adds the
internal `+9` store mapping, fixes the population at 100 and invokes the stock
store mover. Activation resolves through `0x140111b9` to `0x100864a5`; its
subordinate loader accepts logical 0..99 (plus the private -1 sentinel), adds
the same `+9`, records the logical selection and performs the normal UI/tone
refresh. `tools/verify_phase10_librarian_bank_ops.py` pins all veneers,
functions, bounds and literals.

V18 exposes only these exact operations through its existing persistent
worker. CRC-protected `LBMV` requests bind transaction, operation and indices;
`LBWO` responses bind transaction/operation/result and current selection.
Selection has a separate read-only response. Two deterministic 4,448-byte
builds and a third rebuild match SHA-256
`d23bbc3b05090c406aec6cb4aa231f53e76579284a90387b7604a6b93393c7cb`,
have no relocations, and pass the expanded native worker test. A live activation
pulse selected slot 1, read it back, restored slot 0, and retired with loader
fault zero. The first live move run completed its full verified backup and
retired cleanly, but its detached final stdout was unavailable. After the next
normal restart, v18 acquired all 100 slots again into
`41-v18-postmove-bank`. The manifest SHA-256 is the same
`d10a9729...d53e` as `40-v18-move-prewrite-bank`, and a byte-for-byte recursive
comparison of the manifest plus all 100 preset objects found no difference.
The move rollback gate is therefore complete.

That verification also exposed a lifecycle hazard in the old host workflow.
The v18 worker was retired and loader STOP reported clean generation 2, but an
immediate attempt to load v17 timed out during an EP0 OUT transfer and left the
device in the known volatile A+D lock state before a backup directory or
preset write was created. The Rust transport now reports the exact loader
command/index/length on an EP0 failure. More importantly,
`librarian-agent-upload-pulse-active` reuses one already-active v17/v18 worker:
it verifies the complete backup and matching firmware, requires the selected
live bytes and metadata to equal that backup, writes and reads back the
candidate, restores and reads back the original bytes and metadata, then keeps
the same agent active. With a bounded `--activate-hold-ms` (maximum 30 seconds)
on v18 it additionally activates the candidate for an audible window, then
restores both the original object and the prior hardware selection. This
removes stop/reload cycles between editor pulses.
Its static host gate passes 104 Rust tests, all independent fixture tests,
strict Clippy and release compilation. The single-worker path is now live-
admitted below.

The matching retained-write path is
`librarian-agent-upload-commit-active`. It requires the same exact live/backup
binding, creates and fsyncs the existing crash-recovery journal before the
first write, verifies candidate readback, and optionally activates the new
slot only on v18. A failed write or activation moves the journal through
restore-started/restored and reproduces the original bytes, metadata, and
prior selection before returning the error. A successful commit leaves both
the journal and the single worker active, so later edits do not allocate or
reload another task.

The generic `agent-start` entry point now also reads the complete loader status
before its first OUT transfer and requires idle state, zero loader error, zero
agent state and zero last fault. It refuses to replace an active or uncertain
agent rather than allowing BEGIN to discard that state. This does not make an
already wedged A+D application recoverable over USB; a normal power cycle is
still the proven reset boundary.

The offline `librarian-edit-raw-property` command is the first semantic native
object editor. It requires the exact TT 2.61 saved-symbol map and firmware
catalog, validated nesting, a uniquely resolved property, and optional object
and model names to disambiguate repeated property names. It preserves the
existing fixed-width tag and object size; booleans are limited to 0/1 and
float payloads must be finite native scalars. Integer/enum-like tag 2 and tag 5 writes are
explicitly rejected until their typed setter and legal domains are proved. It
cannot insert/remove properties or switch models. Tests produced exact
four-byte-only edits for slot 0's unique
`ChannelVolumeState` and the explicitly selected
`Amp/BritGainJ800/DriveState`; replay remains separately gated.

`tools/build_property_semantics.py` turns the complete catalog into a
hash-bound editor catalog without guessing. Stock `0x10087984` projects
catalog words 2..6 into the runtime descriptor; executable tests of stock
`0x100879e8` prove tag 1 boolean conversion and tag 3 scaling as
`minimum + (maximum - minimum) * normalized`. This authorizes bounded editor
metadata for 21 boolean and 762 scalar descriptors with a normalized live-setter transform. The remaining
47 tag 2 and five tag 5 descriptors stay read-only/unresolved, catalog word 7
is not labeled a default, and model switching remains unauthorized. Artifact
`property-semantics-v1.json` hashes to
`a5641deb45bc2fdf4d606f256616f2f3e3be8e390cb749efbcc33e541b0c715e`.

Semantic catalog v2 additionally exposes the numeric presentation domain for
all 47 tag-2 descriptors from their catalog minimum/maximum without granting a
write. The domains are 0..1, 0..2, or 0..14; all 43 tag-2 bindings observed in
the 100-preset corpus fall inside their corresponding domain. Labels and the
broad typed write contract remain unresolved, so these controls are suitable
for read/display and validation but still fail closed on mutation. Only the
five tag-5 EQ filter-type descriptors remain opaque. V2 SHA-256 is
`a299c81ff89d4d3d15286e68bee3db6dc55d0c1cb24787e879989b87319e7fca`.

V3 closes the catalog classification of tag 5 without pretending it is a
preset control. Every tag-5 descriptor belongs to the sole
`AUDIOBLOCK_5_Band_EQ` model, which occurs only in firmware group
`GuitFixedEQ`, is absent from all 100 native presets, and is unsupported by
the recovered preset record grammar. It remains non-serializable/read-only;
this removes it from the preset editor surface but not from the separate
future fixed-EQ hardware investigation. V3 SHA-256 is
`4ac1da84972e142f05ec79f0ceecce5d9f45b97966eff351f106b8c86480b285`.

The first native-to-JSON export disproved the earlier blanket assumption that
saved tag-3 payloads are normalized. Slot 0 stores `Gate/ThreshState` as
approximately -54.5051; saved payloads are physical/native scalars, while
`0x100879e8` accepts normalized live-setter input and scales it. V4 reconciles
446 observed float bindings by property name against catalog physical bounds;
only `Gate/DecayState` has an observed 0 below its catalog minimum near 0.01,
which is retained as an explicit exception rather than hidden. The Rust editor
now requires finite floats, and `librarian-export-tone-json` emits exact raw
bits plus named `scalar` values while retaining `replay_authorized=false`.
The verified slot-0 document contains 14 objects and 58 named properties.
V4 SHA-256 is `6d1b6468d28ef614b2e1cd25a5946a7c5de8a50c6d91d37565e24814fc26b3db`.

The reverse conversion is now implemented by
`librarian-apply-tone-patch`. A `line6-tt-tone-patch-v1` document identifies
object, selected model and saved-state property by name and supplies exactly
one boolean or physical scalar. The command requires the exact semantic-v4
hash, resolves the corresponding catalog descriptor, rejects type confusion,
nonfinite/out-of-range scalars, enum edits and unknown fields, and emits a new
native object without authorizing replay. A named ChannelVolume 0.5 patch
round-trips through the JSON exporter and produces the same previously proven
native SHA `33b13094...aba0`. Out-of-range and enum-as-scalar tests fail closed.

The first enum subset is also enabled: `FX1MixTypeState`, `FX2MixTypeState`
and `FX3MixTypeState` on `ToneMatchGuitarFlow` accept only integer 0 or 1.
These are the exact three selectors already exercised live by v11 with typed
set, synchronous readback and restore. Other tag-2 properties remain rejected.
An offline named FX1MixType=1 patch round-trips at native SHA
`19d39616...a414c`.

Semantic catalog v5 closes the app-visible tag-2 presentation gap from the
hash-pinned supplied binaries. Image 5's three MixType choice tables decode as
`0=WetDry`, `1=ModWetDry`, and `2=Wet`. Android ParamLayoutDefs 4 and 7 plus
`SliderRow` prove that visible SyncSelect values map `0=Off`, `1=whole`, then
through dotted/triplet subdivisions to `14=32nd`. Forty SyncSelect descriptors
bind `units/Note`; the two rotary descriptors bind `units/Hide` and remain
hidden/read-only. A fresh-bank-bound slot-99 MixType=2 candidate was uploaded,
read back, activated for 750 ms and restored byte-exactly with selection and
metadata rollback; v18 remained generation 1/fault 0. Named patches therefore
admit all three MixType values and all visible 0..14 SyncSelect values. V5
SHA-256 is `2d5d824d...c410b0`; tag 5 remains excluded from preset grammar.

Known-model switching is now available offline through
`librarian-transplant-model`. It does not synthesize defaults: target and donor
must both pass exact symbol-map reconciliation and structural validation, the
same named object must occur uniquely in both, and the requested donor model's
entire selected-model record, property count and property block are copied as
one unit. Offsets and total size are rebuilt, structure is revalidated, and
replay remains false. Slot 0's FX1 was switched from Screamer to the complete
five-property L6BoostPlusEQ block in slot 1 and exported back with 14 valid
objects at native SHA `ce9acfac...bfccdb`.

`librarian-select-catalog-model` extends candidate construction to models not
represented in the bank. Stock load order selects the model before applying
the following counted override block, so the command emits a structurally
valid zero-override candidate after proving the model belongs to the named
firmware group and resolving its exact saved symbol. This is deliberately an
inference about engine defaults, not replay authorization. Slot 0 now has a
validated `Amp/ZenMaster` zero-override candidate (ZenMaster was absent from
the corpus) at SHA `2145757e...ff5497`; a cross-group FX1/ZenMaster request is
rejected. Live pulse/rollback must prove the default behavior before this path
is promoted to normal uploads.

## Official L6Preset v5 import

Corrected x86 Ghidra analysis of the supplied Android application's native
library closes the app-file conversion gap. The initial analysis had falsely
marked the PIC get-PC thunk no-return; the reusable
`FixNoReturnAndDecompile.java` script now clears that flag plus the propagated
caller flow overrides before decompilation. The recovered app path constructs
the native saved-state object first and passes those bytes—not JSON—to
librarian command 12.

`librarian-import-l6preset` implements that conversion offline. It accepts the
same five AMPLIFi-family source device IDs as the stock TT importer, requires
schema `L6Preset` version 5 and all twelve tone groups, and binds every model,
property, type and physical range to the exact saved-symbol map and semantic-v4
catalog. It rebuilds all 14 tone objects, the fixed 23-property GuitarProc
flow, model selection and ordered property overrides, enable/post/mix/mix-type
state, channel volume, tempo, Air level, and the StudioCab/LiveCab pair. The
app's exact microphone mapping is 0=57OnAxis, 1=57OffAxis, 2=421, and 3=U67.
It also preserves the app's special SyncSelect behavior when tempo sync is off
and its `@NoCabinet` behavior. Native bank metadata remains unchanged by
default; `--import-name` replaces only the proven key-0 NUL-terminated bank
name from `data.meta.name`. `--import-metadata` now applies the complete
app-disassembled TT mapping: name, the low/high halves of the 64-bit `tnid`,
tempo, and the saved-symbol tweak slot/parameter. The non-Aeon group table,
cab Level exception and all 23 GuitarProc special parameters are explicit and
fail closed on an unsupported pair. App metadata without a TT-native record is
not invented.

The APK's 3,817-byte `default_preset.json` is an independent correctness
oracle. Rebuilding slot 0 from that JSON while preserving native metadata
produces all 1,212 bytes byte-for-byte at SHA-256
`d91ccb3a0e72a2ec28aeeda6254fd8c94b1cbd31273005606a1150c5644a2db7`.
All 59 `.l6p` files in the APK demo archive also convert successfully, pass
strict native hierarchy validation and exact decode/re-encode identity, with a
maximum result size of 1,252 bytes. The Rust suite is 104 tests plus 18 wire
fixture tests. These are offline serialization results; the output remains
`replay_authorized=false` pending the single-worker v18 live pulse gate.

## Single-worker v18 live admission

After a normal boot cleared the prior volatile A+D lock, loader status was
fully reset: state/error/generation/heartbeat/last-fault were all zero and the
stock firmware version remained 2.61. The hash-pinned v18 image loaded once at
generation 1. Four different command-12 write/readback/activation/rollback
transactions then reused that same worker without STOP or reload:

| Candidate | Native SHA-256 | Result |
|---|---|---|
| ChannelVolume 0.5 | `33b13094...a94aba0` | exact readback, 10-second activation, exact slot/selection rollback |
| known FX1 L6BoostPlusEQ block | `ce9acfac...bfccdb` | exact readback, 10-second activation, exact rollback |
| absent-bank ZenMaster, zero overrides | `2145757e...ff5497` | exact readback, 10-second activation, exact rollback |
| official `Clean: No Amp` L6Preset import | `fdf7a3f0...db8c2b4` | exact readback, 10-second activation, exact rollback |

Every transaction first required live slot 0 bytes and metadata to match the
independently verified 100-slot backup. After all four, slot 0 again reports
name `Fidelity Rhythm`, size 1,212, checksum `0x9187831e`, and the loader is
still active at generation 1 with state/error/last-fault zero. This closes the
host serializer and volatile replay/rollback gate for catalog-valid native
objects, including models absent from the bank and official app-family files.
It does not by itself establish the user's auditory assessment of each ten-
second window or authorize choosing a bank slot for a retained change.

## First retained preset transaction

The user selected slot 99 for the first deliberate retained write. The
candidate was rebuilt from slot 99's own 1,173-byte `User 4` object rather than
from slot 0, so metadata keys 1--5, including UUID, tempo and tweak assignment,
remain byte-identical; only the proven name record and rebuilt tone hierarchy
changed. The resulting 1,180-byte `Clean: No Amp` object has SHA-256
`b12d6f92ee0369e2090b981e52236ea8d81f44e8e56e152530c5ea3ae6f44241`.

The active-session commit created and fsynced journal
`65-slot099-clean-noamp-commit-journal.json`, verified the exact live original
against the complete post-move backup, wrote and activated the candidate, and
finished in terminal `committed` state with generation 1 and last-fault zero.
An independent download then matched the candidate byte-for-byte. After a
normal power cycle, the device returned as stock firmware 2.61 with loader
state/error/generation/heartbeat/last-fault all zero. Reloading exact v18 once
then reported the same slot-99 name, UUID, checksum and size; a fresh download
again matched SHA-256 `b12d6f92...f44241` byte-for-byte. This completes the
retained-write and normal-reboot persistence gate. The reloaded worker remains
healthy at generation 1 for subsequent USB operations.

## Packaged Linux workflow

The high-level `packaging/line6-tt-librarian.sh` workflow now handles status,
one-session listing of all 100 names, exact native/named-JSON export, direct
selection of any slot 0--99, official `.l6p` import, and named tone patches.
The two persistent operations always acquire a fresh complete bank, preserve
the target slot as the native template, validate the candidate, create a
durable journal, commit and activate it, and require an independent exact
readback. The first live arbitrary selector operation changed selection 0 to
99 and verified the hardware readback while v18 remained healthy at generation
1; a second idempotent wrapper selection verified 99 to 99. Wrapper export of
slot 99 reproduced SHA `b12d6f92...f44241` and a 14-object named document.
