# Tuner transition and top-level guitar enable

2026-08-30, read-only static analysis of pinned image 0 and image-5 symbols.
No tuner, property-write, reset, or new firmware command was sent to the TT.

The stock `0x1008807e` wrapper forwards its argument as service index 0,
property 0x25f, through `0x10088064` and `0x10087f48`. The pinned image-5
symbol is **GuitEnable**. Catalog model 0, ToneMatchDesktopMain, contains
this property at file offset 86392 with raw descriptor words
`[0,87224,607,2,3,0,1,1]`. This is distinct from GuitarProc's individual
effect enable fields and from Tuner.Enable (service 2, property 0x251).

The tuner transition function `0x1008832c` executes:

| Requested transition | First write | Second write, only if first succeeds |
| --- | --- | --- |
| Enter tuner (nonzero argument) | Main.GuitEnable = 0 | Tuner.Enable = boolean(argument & 255) |
| Leave tuner (zero argument) | Tuner.Enable = 0 | Main.GuitEnable = 1 |

Instruction checks at 0x10088338 and 0x1008835a test each first return for
a negative error. The final result preserves negative errors and converts
nonnegative results to zero. There is no compensating write if the second
operation fails. Hence a successful first write followed by a failed second
write can leave a partial transition. The wrappers' decompiled `void` return
types are misleading: the assembly preserves the forwarding result in R0,
and the caller tests it. Do not infer success from the decompiler signature.

The separate front-end wrapper `0x10085ed8` updates its local tuner byte at
0x100053ec based on argument == 1, then tail-branches into 0x1008832c.
That local indicator is therefore not proof both DSP writes succeeded.

## Meaning and limits

The sequence supports interpreting GuitEnable as a top-level guitar-path
enable used during tuning. It does not establish the exact DSP graph node,
which physical outputs are muted, or whether USB capture remains active.
Setting GuitEnable=0 is **not evidence of an unprocessed guitar route**.
Likewise, disabling Tuner.Enable alone does not ensure GuitEnable is restored.

For future Phase 8 controls, preserve both original values and verify each
transition with bounded readback and defined compensation. The current
blocking property getter and unproven safe timeout cleanup are not suitable
for that implementation yet. No write gate is passed by this static trace.

Evidence under `evidence/derived/firmware/phase6/`:

- `guitar-top-level-mute.txt` and `guitar-top-level-mute-callers.txt`:
  top-level wrapper and tuner sequence decompilations.
- `guitar-main-enable-wrapper-instructions.txt`: exact service/property
  forwarding and R0-preserving return.
- `guitar-main-enable-wrapper.txt`: typed-value wrapper.
- `tuner-enable-sequence-instructions.txt`: call order, error branches,
  and final error normalization.
- `guitar-shadow-tuner-instructions.txt`: local byte update and tail branch.
- `catalog-audio-properties.json`, `firmware-261-symbols.json`: matching
  catalog/property names, derived from the pinned firmware rather than an
  incompatible mobile-app symbol table.

During this turn the existing bridge status remained state 3/error 0 on
USB 001:086, consistent with reboot still pending. Static investigation
continued without trying either of the newly installed firmware commands.

## Executed wrapper/transition evidence (2026-08-31)

`tests/test_tuner_transition_execution.py` now executes stock 0x1008832c,
both typed wrappers, their constructors, and the actual numeric conversion
helper. Property IO at 0x10087f48 and notification at 0x10087da4 are modeled
leaves. Forty-five cases cover arguments 0, 1, 2, 256, 0xffffffff and both
write results drawn from success zero, positive seven, and negative errors.
No live IO was performed.

This corrects the earlier shorthand that Tuner.Enable receives the argument
unchanged: the boolean wrapper at 0x10088028 takes its LOW BYTE, then the
constructor at 0x100878fc converts nonzero to integer 1 with tag 1. The
GuitEnable constructor instead preserves the full integer with tag 2.
Consequently argument 256 enters the nonzero tuner branch, disables guitar,
and then sends Tuner.Enable=0. Future controls must accept canonical 0/1
values, not arbitrary truthy integers.

The boolean wrapper also calls 0x10087da4 AFTER the property writer, even
when that writer failed. Its notification value is the original UNSIGNED
argument converted to float, not the serialized boolean. For argument 256,
the notification therefore contains float 256 while the property payload is
integer zero. The initial test expectation of signed conversion was disproved
by executing input 0xffffffff: the helper returns float bits 0x4f800000.
The notification's own return is ignored and the property result restored.
This test does not execute the notification's downstream consumers.

The observed call order verifies that a failed first write prevents the second,
a failed second write triggers no compensation, and positive returns are
accepted as success. Together with the normalized and typed Root dispatch
suites, **209 tests passed**. This evidence supports separate mute and tuner
commands with validated values and readback; it does not establish clean
bypass, affected physical outputs, or a completed USB write gate.
