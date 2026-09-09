# Preset state descriptors and wire operations

Offline 2026-08-30. No device commands or firmware modifications. Phase 6
and volatile-write gates remain incomplete.

## State is a separate descriptor family

The saved-preset resolver `0x10082e14` enumerates descriptors through
`0x10082d52`/`0x10082d68`. These read the selected model record using
`0x10081950`, then use `0x10081a3c`. Raw instructions establish:

- model +0x18: state descriptor count;
- model +0x28: state table offset;
- state descriptor stride: 20 bytes;
- state +8: runtime symbol matched against the translated stored key;
- state +16: descriptor ID returned to the caller.

This is distinct from the previously decoded 32-byte property table at
model +0x2c with count at +0x1c. Neither stripping `State` from a name
nor substituting the runtime symbol ID for the descriptor ID is correct.

`tools/bind_preset_state_descriptors.py` reproduces exact model/symbol
matching against pinned image 5, preserving all five descriptor words and
their file offsets. It binds **all 5,900 property records** from the 100
saved working presets to their selected models' state descriptors. No
name-based fallback was used. Report:
`evidence/derived/firmware/phase6/working-preset-state-bindings.json`.

For the selected `ToneMatchGuitarFlow` model, examples are:

| State symbol | Descriptor ID |
| --- | --- |
| CabEnableState | 20 |
| GateEnableState | 19 |
| PostCompEnableState | 11 |

These IDs are scoped to the model/object and operation family. They are
not global RAM addresses or generic live-property IDs.

## Wire-path distinction resolved

`0x10083120` reaches proxy vtable +0x34 through `0x10082ad4`.
For the pinned proxy at `0x140100dc`, that slot is Thumb `0x10082747`.
Raw instructions at `0x10082746` pass **opcode 9** to `0x1008257a`,
with an eight-byte object-ID/state-descriptor-ID prefix and the separate
typed-value payload. The existing sender uses notification request ID
0xffffffff; this does not establish DSP acknowledgement.

The preset mode wrapper `0x10083262` uses vtable +0x30, Thumb
`0x1008276b`. That function sends **opcode 7**, notification ID
0xffffffff, and three words: object ID, selector, value. In the traced
preset load, selector is 1 and value switches 1/0. Its DSP-side meaning
is still unresolved; do not call it transport batching, ownership, or
a safe transaction boundary. The separately traced transport-batch slot
is +0x60, not +0x30.

Ordinary property writes use opcode 5. Thus the previous scalar-property
decoder cannot identify these preset-state frames simply because their
payload sizes are similar. A future host implementation must distinguish
operation family as well as object, descriptor ID, and value encoding.

## Verification and remaining work

27 tests plus 9 corruption subtests pass across descriptor binding,
working/factory decoding, directory integrity, saved symbol mapping and
catalog identity. New tests check all real bindings, exact example IDs,
wrong catalog, absent model selection and missing state symbols.

Next: decode opcode-9/7 frames offline and resolve the DSP-side state-to-
processing relationship, including whether state updates need the mode
sequence. Existing transport scheduling, rollback and readback constraints
still apply. This does not authorize live injection or prove clean bypass.

Evidence: `preset-state-descriptor-resolution.txt`,
`preset-state-descriptor-enumeration.txt`, `preset-state-resolver-instructions.txt`,
`preset-state-catalog-accessors.txt`, `preset-state-catalog-instructions.txt`,
`preset-state-proxy-slots.txt`, `preset-state-wire-operations.txt`,
`preset-state-wire-instructions.txt` in the Phase 6 evidence directory.

## Offline frame decoders and value marshalling

`proxy_message.py` now has distinct `ScalarStateWrite`/`ObjectMode`
types and opcode-9/opcode-7 decoders. Both require exactly three payload
words and request ID 0xffffffff. The existing opcode-5 decoder remains
separate. Tests reject cross-family decoding, truncated/extra data, wrong
word counts and non-notification IDs, while preserving scalar bits including
NaN and all-ones patterns without interpreting their type. Seven focused
tests pass across state/mode and ordinary property writes.

`0x10082aaa` returns typed-value +4 for scalar tags (and follows the
payload pointer for tags 4/6); `0x10082af8` returns four bytes for the
scalar-tag mask. Consequently the scalar state frame contains raw value
bits after object/state IDs, **not a serialized tag/value pair**. The type
must come from its descriptor, not the packet's length. These decoders
intentionally do not attempt variable string/blob marshalling.

The current Ghidra reference database identifies only two direct callers
of `0x10083262`, both in the nested preset parser: mode-on at 0x10083b44
and mode-off at 0x10083baa. This narrows observed usage but does not prove
absence of indirect callers or DSP-side semantics. Evidence:
`preset-mode-call-sites.txt` and `state-value-marshalling.txt`.

No sender or live command was added. The existing SHARC analysis provides
transport-marker windows and partial instruction decoding, not a resolved
opcode-7/9 service dispatcher. That is an open semantic dependency rather
than permission to treat mode-on/off as a transaction or guaranteed mute.

## State readback operation recovered

Readback is a distinct operation too: proxy +0x38 points to Thumb
`0x10082725`. Raw code sends opcode **10**, a caller-provided request ID,
and two words (object handle, state descriptor ID) through `0x100824cc`.
The client at `0x100831b8` allocates an ID through `0x10082278`, registers
the destination through `0x10082376`, then invokes that vtable slot. On
success it tail-calls blocking collector `0x100823cc`; on send failure it
calls the previously audited unsafe cleanup `0x10082424`. Thus it is not
a bounded monitor callback despite performing a logical read.

`proxy_message.decode_state_read()` now validates the opcode-10/two-word
shape and rejects reserved IDs, malformed lengths, and opcode-8 ordinary
property reads. Eight focused tests pass with the state-write/mode and
ordinary-property tests. No state-read sender was added, and no reply was
observed live. The shared pending machinery remains an implementation
constraint for request lifetime, cancellation and late replies.

Evidence: `state-read-proxy-operation.txt`, `state-read-proxy-instructions.txt`,
`state-read-wrapper-window.txt`, `state-read-client-window.txt`. The earlier
exploratory `state-read-proxy-callers.txt` queried 0x10082ade, which raw
inspection subsequently identified as the indirect call instruction inside
the state-write wrapper, not a state-read function entry. Its zero-result
search has no caller-absence significance.

Static string searches in both supplied Mac updater/Central executables
did not name the DSP state protocol. UI `TwoStateProperty` matches are not
evidence of DSP mode semantics. Continue from the recovered state client
and DSP transport rather than conflating those unrelated names.

## Closed tone-editor allowlist

`tools/build_tone_editor_allowlist.py` now projects the SHA-pinned set of 100
working presets into a closed, typed editor surface. It admits 23 named
`ToneMatchGuitarFlow` states: five normalized floats, fifteen booleans, and
three two-value enums. Every observed float decodes as finite 0..1, and every
boolean/enum is limited to 0 or 1. The host interface must select by compiled
name; it must never expose the model-scoped descriptor ID or accept arbitrary
value bits.

`headphoneState` is excluded because its GuitarFlow-local meaning is not
correlated and the separately proven Root Headphone control already exists.
`StudioModeState` is excluded because it may alter cab/output voicing and has
not been physically correlated. The output explicitly retains
`authorized_to_send=false`: this allowlist resolves the editor domain, not the
remaining state-read lifetime or opcode-7 mode-sequence question.

The next firmware candidate should add the allowlist only after it has a
bounded, non-blocking way to establish original values. Each edit then needs a
first-original journal, exact typed readback, reverse-order restoration, and a
single serialized worker operation. V10 remains installed and untouched while
this consolidated successor is designed, preserving the final scheduler slot.
