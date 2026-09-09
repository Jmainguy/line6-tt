# Factory presets decoded from the saved card's matching stock bank

2026-08-30. Offline only; no USB commands, live audio recording, firmware
installation, or card writes. Phase 6 remains incomplete.

## Proven data source and extraction

The original saved card's slot at `0x09800000` has a valid slot header,
zero reserved bytes, and matching payload CRC. Its 524,288-byte payload
at `0x09800200` is byte-identical to official decoded image 9, SHA-256
`51b91ef71bec9410492d2aeba9fd4bb3af858938987476c5369cbce0de6b6c79`.
The slot retains version `0x02600000`, consistent with prior acquisition.
This pass verified this slot, not a new full-card hash.

`0x10016010` maps logical selection n to internal n+9. Open function
`0x10085520` requests directory entry internal+1 through `0x10085264`.
Raw helper `0x10085076` seeks to `4 + entry*8` and reads two words.
The caller uses the first as a storage-sector displacement and the second
as the stream byte length. The sector stream constructor is `0x1000c6d4`;
the storage rounding helpers use 512-byte alignment.

Using those directory entries, `tools/decode_factory_presets.py` decoded
all 100 logical factory selections with the strict record decoder:

- 12,688 records total, 123–130 per preset.
- Selection 0 / internal 9: stream offset `0x9800`, length 1,212 bytes;
  metadata name bytes decode to `Fidelity Rhythm`.
- Selection 99 / internal 108: stream offset 444,416, length 1,173;
  metadata name bytes decode to `User 4`.
- Every stream terminates exactly at its directory length. No truncation,
  unknown value tags, or leftover padding was accepted.

The earlier 4-KiB name scan was a useful layout observation, not a directory
parser. This decoder uses actual directory lengths rather than trimming
zeros or treating every 4-KiB interval as a selectable preset.

Output: `evidence/derived/firmware/phase6/factory-preset-records.json`.
It preserves stream hashes, source offsets, every raw stored key, value
tag, payload bytes, and explicit interpretation limits. It is not a USB
replay or an observation of the currently selected tone.

## Validation

`tests/test_decode_factory_presets.py` checks the actual bank, all 100
nonoverlapping streams, exact total record count, first name/offset/length,
single-byte corruption rejection, and the original-card slot comparison.
The last test needs read access to the root-owned acquisition. The ordinary
user run failed only at that permission boundary; the complete read-only
verification run passed:

```
sudo -n /tmp/line6-tt-pytest.2lRt3r/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_decode_factory_presets.py tests/test_decode_preset_records.py \
  tests/test_firmware_catalog_symbols.py
```

Result: 16 passed. Tests establish framing/source identity, not nested
semantics, current working-bank contents, DSP acknowledgement, or bypass.

## Stored-symbol mapping is a separate object

`0x100840f8` takes a stored word as a table index, seeks to
`context[1] + index*4`, and reads a runtime symbol word through a stream
at context+0x14. The context is `0x10008c10`. It is not a direct catalog
lookup or proof that stored and runtime IDs match.

The context initializer `0x10084358` opens storage object 0 and reads a
28-byte header. It validates fields including an expected identity and
nonzero mapping fields; on an unsuitable header it can rebuild through
`0x10084138` using a writable object before reopening it for reading.
The resulting header fields populate the mapping offsets/counts. This
initializer must not be invoked from our read-only monitor.

Next: resolve the builder/header layout and which store provides object 0,
then reproduce its mapping offline. Also distinguish factory and working
preset banks before attributing any stored preset to the running TT.

Static artifacts in the Phase 6 evidence directory:
`preset-storage-open.txt`, `preset-storage-backend.txt`,
`preset-storage-directory*.txt`, `preset-storage-index-*.txt`,
`preset-symbol-context-literal.txt`, `preset-symbol-remap-init.txt`,
`preset-symbol-remap-users.txt`, `preset-symbol-remap-builder.txt`.
