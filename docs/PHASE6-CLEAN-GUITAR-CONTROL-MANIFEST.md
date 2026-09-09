# Clean-guitar control manifest — static candidate only

> Later Phase 10 closure: the four output-named Root fields below are now
> proven GPIO-derived physical jack-presence mirrors. They are excluded from
> the product output-control surface; only their historical bounded diagnostic
> ABI remains. See `PHASE10-OUTPUT-JACK-DETECTION.md`.

2026-08-31. `tools/build_clean_guitar_manifest.py` turns the pinned 2.61
catalog evidence into a deterministic, machine-readable experiment manifest.
It performs no USB access and sets `authorized_to_send=false` at both the
manifest and model-selection levels. Two tests pass, including exact identities,
ordering, wrong-image rejection and rejection of changed descriptor semantics.

The manifest identifies the stock Amp selection precisely:

- catalog symbol `Bypass`, display name `No Amp`
- global catalog model 66; Amp service-group ordinal 64
- numeric payload entry 67; 396 bytes
- payload SHA-256 `c79555ea...1202a6`
- proxy operation 3

It separately identifies ten tag-1 GuitarProc controls whose catalog range
accepts zero and whose names describe processing-stage enables:

| Stage | Wire ID | Catalog key |
| --- | ---: | ---: |
| FX1Enable | 15 | 0x240 |
| FX2Enable | 14 | 0x23f |
| FX3Enable | 13 | 0x23e |
| FX4Enable | 12 | 0x23d |
| WahEnable | 11 | 0x23c |
| VolumePedalEnable | 16 | 0x241 |
| PostCompEnable | 17 | 0x242 |
| PostEQEnable | 18 | 0x243 |
| GateEnable | 20 | 0x245 |
| CabEnable | 21 | 0x246 |

These are disable *candidates*, not proof the resulting path is flat. Catalog
names/ranges do not prove DSP implementation, successful application, unity
gain or frequency response. `StudioMode` is explicitly conditional rather
than silently forced: its effect with CabEnable=0 needs differential testing.

The manifest deliberately preserves and measures input/output gain,
ChannelVolume, Master and all four named output switches. It excludes
GuitEnable from bypass operations: GuitEnable=0 is the verified top-level
guitar mute used by tuner transitions. Mix and Post-placement fields are not
treated as enable controls. Selecting No Amp must precede stage disabling,
and the future write transaction must first read/journal originals, verify
readback, and compensate in reverse order on failure.

This narrows the clean-path experiment from an informal preset concept to one
exact model load plus ten bounded scalar changes and one conditional variable.
It does not pass the Phase 8 write gate or Phase 9 measurement gate. The model
load still depends on the unfinished bounded request/reply lifecycle, and the
property changes require rollback/readback infrastructure. Nothing was flashed
or sent to the TT.

## Priority Linux USB control ABI

The generated manifest now pins the first five controls needed by the user's
priority order:

| Role | Property | Catalog key | Wire ID | Tag | Proven host-side route |
| --- | --- | ---: | ---: | ---: | --- |
| Main left | MainOutL | `0x399` | 2 | 1 | Root normalized setter |
| Main right | MainOutR | `0x39a` | 5 | 1 | Root normalized setter |
| Amp out | Ampout | `0x39b` | 6 | 1 | Root normalized setter |
| Headphone | Headphone | `0x261` | 7 | 1 | Root normalized setter |
| Guitar mute | GuitEnable | `0x25f` | 3 | 2 | Tuner/service-specific route required |

The four output switches use stock `0x100879e8`: input is clamped to 0..1
and tag 1 sends integer zero or one at the strict `>0.5` threshold. Executed
ARM tests cover all four names, eight boundary/out-of-range inputs and both
successful and negative proxy replies. `GuitEnable` must not be sent through
that function: its tag 2 path returns `-45` without calling the proxy. Its
known mute semantics therefore do not authorize an implementation until the
tuner/service-specific writer is connected to the same readback/rollback
lifecycle.

The fixed transaction ABI is: acknowledged read, journal original bits, one
bounded write, acknowledged readback, and reverse-order compensation on any
mismatch. It admits at most these five enumerated controls, never an arbitrary
address or property ID, and remains volatile until a separate persistence gate
passes. Generated artifact SHA-256 is `4cc4db34...f9c3`; 130 focused manifest
and executed-setter cases pass.

The first fixed read-policy join is now implemented offline in
`firmware/tt-priority-control-policy.h`. It builds exactly five entries from
one caller-supplied, freshly validated Root peer handle and the fixed wire-ID
sequence `2,5,6,7,3`; zero handles and invalid storage fail without changing
the old policy. The host-facing selector can therefore never supply an object
handle, property ID, address or opcode. `src/dsp_read.rs` has the matching
typed `PriorityControl` namespace and accepts a value only when the result is
complete, successful and canonical boolean `0/1`.

This is deliberately not live policy activation. The remaining binding gate
is to populate that one peer handle only after successful Root/service
reconstruction, under the same exclusion used by the already-linked entry
revocation hook. A pointer snapshot or unchanged reused Root address remains
insufficient. The C policy/frame test, six focused Rust tests, strict Clippy
and whitespace checks pass. No USB control write or firmware change occurred.

The remaining initial-generation gate has since been implemented in the
combined offline reader. The original service initializer must return success,
and all eight runtime Root descriptors must exactly match the repeated live
snapshot before the five-entry policy is published under reader exclusion.
Used sessions, failed initialization, pointer mismatch and descriptor mutation
remain empty and cannot reopen. Linked ARM execution tests pass; the candidate
is still uninstalled and has not issued a DSP request.

Reproduce:

```sh
PYTHONPATH=tools python tools/build_clean_guitar_manifest.py
python -m pytest -q -p no:cacheprovider tests/test_clean_guitar_manifest.py
cc -std=c11 -Wall -Wextra -Werror -Ifirmware \
  tests/priority_control_policy_test.c -o /tmp/priority-control-policy-test
/tmp/priority-control-policy-test
cargo test dsp_read --all-targets
cargo clippy --all-targets -- -D warnings
```
