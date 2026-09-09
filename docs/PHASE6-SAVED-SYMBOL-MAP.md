# Saved preset-symbol translation recovered

2026-08-30, offline analysis of the original acquisition. No device commands
or writes. Phase 6 remains incomplete.

## Source binding

`0x10016160` initializes two stores with `0x10085390`:

- context `0x100071a8`, base sector `0x4a001`, capacity parameter 0x400,
  object-size parameter 8;
- context `0x100071c8`, base sector `0x48001`, capacity parameter 0x2000,
  object-size parameter 0xffe.

It passes the second store to symbol-map initializer `0x10084358`, and
the first to preset setup `0x10083f40`. These bases are not the factory
firmware slot: their byte offsets are `0x09400200` and `0x09000200`.
Thus factory-image identity alone does not establish the current working
preset store. The store initializer includes directory reconciliation and
format/write paths; it must never be invoked as a passive read helper.

The saved symbol store's object-0 entry at directory +12 is sector
displacement 2, length `0x1ffc00`. Its object begins at `0x09000600`.
The 28-byte header has these words:

| Field | Saved value |
| --- | --- |
| Magic | 0x50414348 (bytes `HCAP`) |
| Firmware identity | 0x02610000 |
| Embedded catalog offset | 0x80200 |
| Stored-to-runtime table offset | 0x40200 |
| Runtime-to-stored table offset | 0x200 |
| Stored slot count | 953 |
| Runtime symbol count | 944 |

The complete object SHA-256 is
`ccaaac522ed7d94f0091a778fbc8fbb7b08c314b36eb128181f7f25f02249442`.

## Verified mapping, not guessed same-number names

`tools/decode_saved_symbol_map.py` checks the exact directory and header,
all mapped target bounds, and every reverse mapping's round trip. It also
requires the embedded catalog bytes to equal the hash-pinned official
image-5 symbol table. The report preserves all entries and source hash:
`evidence/derived/firmware/phase6/saved-preset-symbol-map.json`.

- All 944 runtime symbols have a valid reverse mapping.
- 343 mapped stored IDs differ from their runtime IDs.
- Nine slots map to 0xffffffff: 2–7, 597, 604, 606.
- Stored 595 maps to runtime 916, `ToneMatchDesktopMain`.
- Stored/runtime 96 is `Bypass`; 535 is `Amp`; 605 is `GuitInputGain`.

These names describe symbols, not bypass acceptance or the current signal.
The saved acquisition is historical, not a live map snapshot. Applying it
to a factory or working preset requires retaining that source association.

The builder at `0x10084138` maintains both mapping directions by looking
up names in the supplied catalog, fills absent mappings, appends new stored
slots, copies the catalog, and updates the header. Its explicit compatibility
rename is `ToneMatchMain` -> `ToneMatchDesktopMain`, backed by literals
at `0x14010154` and `0x14010162`. This explains why table indexes must not
be assumed stable across device variants or firmware catalogs.

## Tests and remaining work

The existing preset/catalog tests plus three new map tests pass:
19 tests, 9 corruption subtests. Checks cover the real acquisition,
header/offset/count corruption, embedded-catalog mutation, inverse mutation,
out-of-range targets, and truncated objects. Root read access was needed
for the acquisition; tests ran with `sudo -n` and pytest caching disabled.
Only saved files were read. The new report was created exclusively.

Next: decode the working preset store at `0x09400200`, bind its records
to this saved mapping, and distinguish property-key positions from local
metadata indexes before annotating them. Do not translate every numeric
key indiscriminately: only property-block keys and tag-7 values are remapped
by the stock record reader under its mapping flag.

Static evidence: `preset-symbol-map-construction.txt`,
`preset-symbol-header-literals.txt`, `preset-symbol-map-defaults.txt`,
`preset-symbol-map-callers.txt`, `preset-symbol-rename-strings.txt`,
`preset-store-initialization.txt`, `preset-store-init-literals.txt`,
`preset-store-geometry.txt`, under `evidence/derived/firmware/phase6/`.
