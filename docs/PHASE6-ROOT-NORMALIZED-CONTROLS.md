# Root normalized controls: executable stock evidence

> Later Phase 10 closure: stock GPIO poller and event-consumer disassembly
> proves `MainOutL`, `MainOutR`, `Ampout`, and `Headphone` are physical
> jack-presence mirrors, not output controls. See
> `PHASE10-OUTPUT-JACK-DETECTION.md`.

2026-08-31. `tests/test_root_normalized_setter.py` executes the pinned stock
function at 0x100879e8, including its actual software floating-point helpers.
Only the final proxy write at 0x100830d4 is modeled. No device writes occur.
Descriptors are projected from the pinned image5 ToneMatchDesktopMain catalog
using the fields copied by stock 0x10087984: key, tag byte, wire ID, source
words +20 and +24. These are not inferred current property values.

## Results

| Properties | Tag | Stock normalized-setter behavior |
| --- | --- | --- |
| MainOutL, MainOutR, Ampout, Headphone | 1 | Clamp input to 0..1, then send integer 1 only if input >0.5; otherwise send 0 |
| GuitInputGain, GuitOutputGain, Master | 3 | Scale the clamped input using descriptor bounds; these catalog bounds are float 0..1 |
| GuitEnable | 2 | Return -45 without calling the proxy writer |

The exact 0.5 boundary sends zero. Binary values are integer bits 0/1 in the
typed payload, not float bits 0/1. For binary properties, the caller's float
argument is overwritten with float 0 or 1. For float properties it is replaced
with the scaled value. These mutations happen BEFORE the proxy result is known;
they still occur when the modeled proxy returns -9. A changed caller value
therefore cannot serve as acknowledgement that the DSP applied a setting.

The suite covers eight properties, eight inputs (-1, 0, .25, .5, .5001, .75,
1, 2), and two proxy outcomes (0 and -9): **128 cases passed**. Negative and
over-one inputs are clamped; NaN/infinity behavior is not covered by this suite.
The real ARM code resolves the final Root object/wire ID/tag/payload arguments.
No numeric helper or normalized transformation is mocked.

## Consequences for Linux USB controls

Do not present the four named output properties as independent volume sliders
or arbitrary routing selectors based on their names. The verified stock
normalized path exposes binary values. Physical meanings (enable, mute,
selection, polarity) still require DSP analysis and later live measurement.
This result neither proves nor rules out additional routing controls elsewhere.

GuitEnable needs a typed path rather than this normalized helper. The lower
typed wrapper can forward its descriptor (see PHASE6-ROOT-PROPERTY-DISPATCH.md),
but its legal values and audible semantics still need proof. Master also has
a separate front-end quantized table path; this lower helper's continuous float
mapping must not be confused with the front-panel behavior.

The cancellation ownership provider remains unresolved. A fresh direct-call
scan reproduced the already-documented two descriptor-builder callers and
five wrapper callers (including tail branches); it did not extend producer
coverage. A scan found no literal Thumb entry pointers to those three routines
in the primary/secondary image regions, but that does not exclude computed
indirect calls or interior entries. No closure claim follows from the scan.

Phase 6 and the subsequent live-control gates remain incomplete. These tests
advance control semantics only, not permission to issue a USB/DSP write.
