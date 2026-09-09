# Preset dispatch investigation

The A-to-D observation establishes counter movement, not the content of the
211,200 transmitted bytes. No replay packet or preset-selection callable
address has been established from that measurement.

Offline searches in the pinned element-map project found `PresetName` at
0x140103ca and `ToneState` at 0x14014966, with no recorded referring
functions (`preset-string-users.txt`). The catalog symbol extractor, which
validates the pinned image-5 symbol table, identifies ToneState as symbol
181 (0xb5) and Tone as 183 (0xb7). Neither symbol name identifies the front
panel preset state by itself.

An instruction-scalar search for 0xb5/0xb7 found only `subs r3,#0xb7`
at 0x1000c2b8, outside a currently defined function. That instruction is not
evidence of a Tone symbol use: the constant may be arithmetic unrelated
to the symbol table. It must not be promoted to a preset dispatch target.
Evidence: `tone-state-symbol-users.txt` under the Phase 6 evidence directory.

These name/scalar routes did not resolve the preset handler. Continue from
the actual front-panel event dispatcher and known model-selection callers,
not guessed symbol IDs or a division of byte-count deltas by message size.
No live requests, state changes, or firmware builds occurred in this pass.

## Front-panel selection to preset processing

Follow-up offline disassembly on 2026-08-30 resolved a stronger path than
the name searches above. The user's stimulus was pressing the front Tone
button and changing A to D, without a phone app. The counter observation
remains interval-correlated activity, not an exact packet trace.

The previously traced input handler `0x100864f4`, selection cases 3–6,
calls `0x100864a4`. That routine calls `0x10016134`, then
`0x10016010(selection)`, checks negative results, updates local selection/
bank fields when appropriate, and refreshes effect shadows. The physical
button-to-event mapping is still not independently established.

Raw instructions establish this internal selection mapping:

| Logical selection | Internal identifier passed to `0x10015a38` |
| --- | --- |
| 0 through 99 | selection + 9 |
| 0xffffffff sentinel | 0 |
| Other values | return -3, no load |

These are internal identifiers, not SD sectors, firmware-image indexes,
or USB request numbers. Do not send them as a guessed protocol command.

`0x10015a38` locks through `0x10087acc`, opens a processing context via
`0x10083c7c`, then performs the following success-path sequence:

1. `0x10088380(0)`.
2. Process records with `0x10083d84(context)`.
3. `0x10088380(0x3f800000)`.
4. Close via `0x10083e84`, call `0x10088438`, unlock, then notify through
   `0x10015a28` using the reverse-mapped logical selection.

Each of the first four operation results and the final helper result is
tested for a negative value. The literal callback bindings at
`0x10015abc` are `0x100157b9`, `0x10015e85`, and context `0x1000728c`.
The constructor stores the callbacks at context +0x54 and +0x58;
the record parser invokes them for record boundaries and property records.
`0x10015e84` forwards to `0x10015e4c`. Full record semantics and the
remaining callback bodies are not yet established here.

## Guitar-input gain around loading

Raw instructions, rather than the decompiler's inferred void return,
show `0x10088380` tail-branching to `0x10088164` with service 0,
property `0x25d`, and the caller's scalar bits. `0x10088164` builds
a tag-3 value through `0x100878f4`, calls `0x10087f48`, and preserves
its return in r0. The pinned image-5 symbol table names property 605
(`0x25d`) **GuitInputGain**. The two scalar bit patterns represent
floating-point 0.0 and 1.0.

This is consistent with muting the guitar input during preset loading.
It is not proof of analog gain, DSP acknowledgement, bypass, or a clean
signal. In particular, the parser-error path closes and unlocks without
executing the gain-1 call. A failed load after a successful gain-0 request
can therefore leave that requested setting unrestored in this function.
This is a static failure-path finding; no failure was injected live.

The blocking locks, record processing, and downstream DSP operations make
this function unsuitable for a direct call from the USB control handler.
Do not turn the recovered address into a live preset command until its
execution context and bounded completion/error recovery are implemented.

Evidence in `evidence/derived/firmware/phase6/`:

- `preset-selection-storage-path.txt` and `preset-selection-storage-instructions.txt`
- `preset-slot-load.txt` and `preset-slot-load-instructions.txt`
- `preset-load-level-helper.txt` and `preset-load-level-instructions.txt`
- `preset-load-callback-literals.txt` and `preset-load-callbacks.txt`
- `preset-property-callback.txt` and `preset-property-wrapper-instructions.txt`
- `firmware-261-symbols.json` (pinned firmware table, not app symbols)

Next: trace `0x10015e4c` and the boundary callback into the known DSP model/
property APIs, preserving the nonblocking host-command requirement.
No additional live interaction, recording, flash, or reboot was needed.
Phase 6 and clean-guitar validation remain incomplete.

## Nested DSP application and offline framing decoder

Further disassembly resolves the actual DSP work to `0x10083a8c`, called
by the outer record parser. The +0x58 callback above is instead a local
metadata-copy path: it truncates the key to eight bits, accepts indexes
0..9, and copies a typed value into `0x10007130 + index*12 + 4` through
`0x10015810`. It is not the DSP property setter.

The boundary callback accepts type 1 and literal `0x47545254` (bytes
`54 52 54 47`, ASCII `TRTG` in memory), returning the service-0 object
through `0x10087ae4(0)`. No expansion of that four-character tag is assumed.

For normal load mode (context +0x6c == 0), the nested parser resolves
the child object using `0x10082cc4(parent, symbol, &child)` or the
root helper `0x100833a8(low_byte)` when no parent exists. Its cases are:

| Record key | Action |
| --- | --- |
| 0x80000003 | Require value tag 7; recursively process a child |
| 0x80000004 | End object; if the local flag was set, call `0x10083262(object,0)` |
| 0x80000005 | In normal mode, require tag 7, resolve model via `0x10082dc2`, conditionally call `0x10083058`, then call `0x10083262(object,1)` and set local flag |
| 0x80000006 | Require tag 2 count; read that many property records, resolve each through `0x10082e14`, then write through `0x10083120` |

`0x10083120` reaches typed proxy submission `0x10082ad4`. The mode calls
at `0x10083262` dispatch through proxy vtable +0x30 with arguments
object ID, 1, and the mode value; this is **not yet proven to be the
separately audited TX batching vtable +0x60 operation**. Do not conflate
them. Error exits from the recursive parser do not all balance its
mode-1 call with mode-0. No live failure was injected.

Raw reader `0x1008366c` establishes unpadded little-endian framing:
u32 stored key, u16 value tag, then no payload for tag 0; four payload
bytes for tags 1/2/3/7; or u32 byte length followed by that many bytes
for tags 4/6. Stock optionally maps property keys and tag-7 payloads
through `0x100840f8`, so stored words are not automatically runtime
symbol IDs. The stock reader can truncate variable data to its scratch
buffer and consume the remainder; the offline decoder preserves it all.

`tools/decode_preset_records.py` implements only that framing for an
already extracted stream. It bounds input size/record count, rejects
unknown tags and every short header/length/payload, preserves raw bytes,
and explicitly reports no symbol mapping, nesting validation, or replay
authorization. It does not locate presets in the SD image or send USB
traffic. Eleven synthetic tests pass, including every nonempty truncated
prefix of each supported record type and resource limits. Validation
against an extracted stock preset stream remains outstanding.

Additional evidence: `preset-record-application*.txt`,
`preset-boundary-tag.txt`, `preset-nested-model-application.txt`,
`preset-nested-model-instructions.txt`, `preset-record-reader*.txt`, and
`preset-batch-*-instructions.txt` in the Phase 6 evidence directory.

Next implementation input: recover the storage stream boundary and symbol
remapping, then decode real preset bytes from the saved disk image. This
avoids invoking the blocking stock loader merely to discover its data.

Follow-up: all 100 selectable factory streams now decode using their actual
directory lengths and match the saved card's factory payload. See
`PHASE6-FACTORY-PRESET-RECORDS.md`. Runtime symbol remapping and current
working-bank identity remain separate unresolved steps.
