# Stock Master level mapping — 2026-08-31

Native Linux USB priorities now favor outputs, mute/clean signal, then tones.
This is a static output-level result, not a passed write gate.

The existing element-aware export of setter `0x10085fb0` shows a special
branch for catalog key `0x260` (Master). It passes the supplied scalar and
the float constant 24.0 (literal `0x1008614c`) through `0x100894b4`, then
`0x10089840`, clamps the resulting integer to 0..24,
loads the corresponding table word, constructs a tag-3 scalar, then calls
`0x10087f90(0, 0x260, ..., value)`. Negative forwarding results return before
the subsequent local indication update. The decompiled return signature is
not treated as a definitive ABI. Float-to-integer rounding details and
non-finite input behavior remain unverified.

Literal `0x10086160` resolves to table `0x140101e8`. In the pinned decoded
image this is file offset `0x17ff0`: secondary payload offset `0x17e08` plus
`0x1e8`, NOT file offset `0x101e8`. `analyze_master_level_table.py` verifies
the full stock SHA, loader structure and table placement before decoding.

The 25 IEEE-754 single-precision values, rounded for display, are:

```
0, .09, .105, .115, .16, .20, .24, .28, .32, .36,
.40, .44, .48, .52, .563, .607, .651, .695, .738,
.782, .825, .869, .913, .956, 1
```

The analyzer prints every exact raw word as well as its decoded value.
These are stock lookup values, not measured linear gains or dB values.
They do not establish separate MainOut/Ampout/Headphone volume controls.
The raw proxy setter and this stock front-end setter are different layers:
do not apply this integer table to every tag-3 property.

Evidence: `evidence/derived/firmware/element-aware-request-scalars.txt`,
function `10085fb0`; pinned catalog Master key 608/tag 3/wire property 4;
`tests/test_master_level_table.py` verifies all 25 entries and rejects a
different source image. Run with `python3 -m unittest discover -s tests
-p test_master_level_table.py` from the repository root.

Next relevant proof: bounded live Master property read and DSP/physical
output correlation, followed by journaled volatile writes only after the
Phase 8 gate. This work made no USB request, flash, reset or audio change.

## Executed setter and error-path verification

`tests/test_master_setter_execution.py` now runs the actual stock setter AND
both numeric helpers in the emulator. Only the remote-forwarding function
`0x10087f90` and later indicator update `0x1008598c` are modeled leaves.
The exact pinned secondary payload is mapped at its declared SPIFI base;
no hand-reimplemented conversion is substituted.

Finite input observations: 0 -> index 0, .01 -> 0, .25 -> 6, .5 -> 12,
.99 -> 23, 1 -> 24, -1 -> 0, 2 -> 24. Thus the observed stock front-end
input is normalized, not an integer 0..24 supplied directly by a USB client.
Tests verify the exact forwarded table word, scalar tag 3, service 0,
key 0x260, caller mode argument, preserved stack and final result for
forwarding returns 0, +7, and -9. These samples do not establish all rounding
boundaries, NaN/infinity handling, DSP gain units, or physical output coverage.

Important rollback distinction: at `0x10086020` the setter writes the
converted index to **0x100054e0**, then clamps it there BEFORE invoking
the DSP-forwarding function at `0x1008604e`. A forwarding failure leaves
that index changed. On negative return it preserves the prior mode/indicator
word at **0x10005554** and skips `0x1008598c`; successful forwarding clears
that word and calls the indicator update with zero. The tests confirm both
paths. Therefore a Master shadow snapshot is not acknowledged DSP state and
cannot serve as the sole write-verification or rollback source.

26 combined tests passed (24 setter cases plus two table tests):

```sh
/home/jmainguy/.cache/line6-tt-re-env/bin/python -m pytest -q -p no:cacheprovider tests/test_master_setter_execution.py tests/test_master_level_table.py
```

The reboot removed the old `/tmp` Python environment. The replacement above
is under the user's cache and contains capstone 5.0.9, unicorn 2.1.4, and
pytest 9.1.1; no production client or installed firmware was rebuilt.

## Root output properties are silently ignored by this front-end setter

An additional actual-instruction test covers service 0 and service -1 with
MainOutL (0x399), MainOutR (0x39a), Ampout (0x39b), Headphone (0x261),
GuitEnable (0x25f), and GuitInputGain (0x25d). For each, `0x10085fb0`
returns **zero without forwarding anything**. Its root branch handles only
Master (0x260) and GuitOutputGain (0x262); other keys jump to `0x10086148`
and return zero.

The twelve cases verify the entire executed instruction sequence, permit
only stack writes, and use an unmapped poison value pointer to demonstrate
that these branches never inspect the supplied value. Together with the
Master conversion/table cases, 38 tests pass.

Consequently this front-end entry is unsuitable as a universal Linux USB
output/mute setter: zero return can mean an ignored request. This is not
evidence the DSP lacks those controls. The stock GuitEnable wrapper already
uses a different route: `0x10088064` constructs its value and calls
`0x10087f48` directly (see `PHASE6-TUNER-GUITAR-ENABLE.md`). Direct routing
still requires validated property identity, DSP reply handling and rollback;
the test does not authorize calling it live.
