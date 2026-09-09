# Historical working presets: named records

Offline, 2026-08-30. No USB requests, live capture, firmware changes or card
writes. This advances Phase 6 interpretation, not live bypass validation.

`0x10083f40` binds the preset subsystem to the store supplied by
`0x10016160`: context `0x100071a8`, base sector `0x4a001`, hence byte
offset `0x09400200`. Geometry helper `0x10085380` computes
`(capacity_sectors*512 - 4)/(object_sectors*512 + 8)`. With parameters
0x400 and 8, this gives 127 directory entries, each eight bytes after
the four-byte integrity field. The two sector-rounded directory copies
occupy 2,048 bytes. Objects are bounded to eight sectors/4,096 bytes.

`tools/decode_working_presets.py` reads only the fixed 512-KiB store and
the separately verified saved-symbol object from the same acquisition.
It follows the 100 logical preset entries (internal selection +9), checks
bounds and nonoverlap, decodes exact stream lengths, and annotates only:

- keys inside counted property blocks;
- tag-7 symbol values, including metadata symbol values.

Local metadata indexes are deliberately not translated as property names.
Malformed property counts, control tags inside a property block, and
out-of-range symbol references are rejected. Nested object topology is not
yet validated or reconstructed.

## Results

All 100 working presets are nonempty and decode to 12,708 records.
Every annotated symbol resolves through the saved mapping; none maps to
the nine unmapped slots. The store SHA-256 is
`508493b03969fc68ee6057c2414743f3e1d44f16788bc8b7c377d792d1263bf2`.
Report: `evidence/derived/firmware/phase6/working-preset-records.json`.

Named property records include `CabEnableState`, `GateEnableState`,
`PostCompEnableState`, `PostEQEnableState`, `WahEnableState`,
`VolumePedalEnableState`, `FX1EnableState` through `FX4EnableState`,
FX placement/mix state, and model parameters. These stored-state names
must not be substituted blindly for the previously traced live service
properties such as `FX1Enable`. Resolving how their descriptors relate
is a subsequent step toward clean-path control.

Tests covering real working data, bounds/overlap corruption, property-block
roles, invalid references, real symbol mappings and factory framing pass:
20 tests plus 9 corruption subtests. The root-owned saved acquisition was
read through `sudo -n`; pytest cache writes were disabled. Only a new,
exclusively created JSON report was written by the extraction command.

## Integrity limitation and next steps

The report explicitly retains `directory_crc_verified=false`: bounds and
source hashing are not directory-integrity validation. Stock validator
`0x100851be` compares the leading word against the result of
`0x10014972` over entry_count*8 following bytes. That helper reads chunks
of at most 128 bytes and feeds `0x100147c4`; initializer starts at zero,
update complements before and after a table-driven reflected recurrence,
and finalizer returns the current word. Confirm its lookup table before
implementing an equivalent host check. Then validate both directory copies
and their selection/reconciliation rule before claiming a boot-selected
working-bank interpretation.

No current selection or DSP acknowledgement follows from historical card
contents. Clean guitar, transactional writes/rollback, and later phase gates
remain unproven.

Additional static evidence: `working-preset-store-binding.txt`,
`working-preset-directory-validation.txt`, `working-preset-directory-crc.txt`,
`working-preset-crc-primitives.txt` in the Phase 6 evidence directory.

## Follow-up: directory integrity and object hierarchy verified offline

The previous integrity limitation is resolved for this saved working store.
The CRC update's literal at `0x100147ec` points to `0x20001aec` in the
third primary load element. The decoder hash-pins image 0 and checks all
256 table entries against reflected polynomial `0xedb88320`; with the
observed initialization/complement/finalization this matches host zlib CRC32.
Both directory copies have stored/calculated CRC `0xc6b9397f`. Their
127 entry pairs are byte-identical, so this acquisition does not require
choosing between divergent valid directories. The decoder rejects bad CRCs
or divergent copies rather than simulating repair or choosing by guess.

The new `hierarchy()` decoder reconstructs section/object boundaries,
models and counted property blocks from the annotated records. It limits
nesting to 16, rejects unmatched ends, unfinished sections/objects/blocks,
unresolved object symbols, and misplaced model/property records. It does
not infer audio connections or live object addresses from parentage.

All 100 saved presets contain exactly 14 objects: `GuitarProc` and these
13 children: Gate, VolumePedal, Wah, FX1, FX2, FX3, FX4, Amp, Air,
StudioCab, LiveCab, PostComp, PostEQ. In selection 0, for example:

| Object | Stored model |
| --- | --- |
| GuitarProc | ToneMatchGuitarFlow |
| Amp | BritGainJ800 |
| StudioCab | 4x12BritT75Studio421 |
| LiveCab | 4x12BritT75Live2x12 |
| PostComp | SharcPodFixedComp |
| PostEQ | ParaGraphic4_band |

This locates saved amplifier parameters under Amp rather than conflating
similarly named Gain/Level properties across effects. Both cabinet objects
exist in the hierarchy; that alone does not tell us their output routing
or whether either is enabled in a particular live path.

Authoritative follow-up report:
`evidence/derived/firmware/phase6/working-preset-hierarchies.json`.
The preceding flat/CRC-only reports remain historical artifacts. The new
report sets directory and nesting validation flags true, while retaining
`current_device_state=false`. No byte in the saved store was changed.

24 tests and 9 corruption subtests pass across working presets, symbol
mapping, factory presets, record framing, and catalog identity. Bounds and
overlap tests now recompute directory CRCs after mutation, ensuring they
exercise the intended bounds/overlap rejection rather than stopping early
at CRC failure. Tests also cover independently corrupted copies, different
but CRC-valid copies, wrong stock image, hierarchy depth, unfinished
hierarchy, and model/property records outside objects.

Next: resolve the saved `*State` descriptors to the model's live control
properties, particularly cabinet/EQ/effect enables and amplifier model
selection. This is needed before designing bounded reversible control;
neither parentage nor stored state passes live clean-guitar or Phase 8 gates.
