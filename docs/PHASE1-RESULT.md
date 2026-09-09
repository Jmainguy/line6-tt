# Phase 1 result: stock installation and rollback proven

Phase 1 completed on 2026-08-30 without Windows or Wine. The independently
verified lower-level method is a guarded complete microSD write followed by
`fsync` and a complete physical reread. It was exercised twice against the
same TT, including a rollback from the live-disproven v2 image to pinned stock.

## Pinned inputs and method

- Official 2.61 L6IA: SHA-256
  `1466963c63840c88d9cd38a53c268bf191704c48dec97d5ae998aa46d02f85cd`.
- Two independent original-card acquisitions: 3,965,190,144 bytes each,
  byte-for-byte equal, SHA-256
  `d4cb3f79f15269f85c015b2d66a343c05768893e3121e9d9329f8c25f153422b`.
- Rebuilt pinned stock card: the same size and SHA-256 as both acquisitions.
- Guarded writer: `tools/write_replacement_card.py`, SHA-256
  `6b766592704abd45f4a1f60573964faf19385087b1af8824d2e9aa0e48a073e9`.

Both physical installs used this exact command form:

```sh
sudo -n env PYTHONPATH=tools python3 tools/write_replacement_card.py \
  evidence/derived/card-layout/tt-stock-261-built.img /dev/sda \
  --confirm-device /dev/sda \
  --confirm-image-sha256 \
  d4cb3f79f15269f85c015b2d66a343c05768893e3121e9d9329f8c25f153422b \
  --confirm-erase ERASE-REPLACEMENT-CARD
```

The target was independently resolved each time as the removable
3,965,190,144-byte USB card reader, never by stale device name alone.

## Installation and rollback results

| Check | Result | Evidence SHA-256 |
|---|---|---|
| Write/readback 1 | all 3,965,190,144 bytes equal pinned stock; zero tail | `3f9b5f3c019378e7b235949394791d5dd7303c4643b10906f5f773cbf640ec5e` |
| Normal boot 1 | `0e41:5064`, stock 2.61, expected UAC2/JACK topology | `4343a44c7ae4043352150f0f4342174b6f36466c957f1ac2f57640d0bc3cab69` |
| Tone+Tap 1 | B+D; protocol/product/six-image 2.61 inventory pass | `8dc3f2fbf4036a50d8b66e04dbac4f30cf377f1bb1bc3fa342ed27c852bd6dbf` |
| Pre-write 2 | card is exact v2 `ca05d322...b0e2`, proving a real rollback | `1427d4a83509562079f77b65812198b5417b505fba0fb569f6a1e8ca50b51ed3` |
| Write/readback 2 | all bytes equal pinned stock; zero tail | `c2eae67c095e8cdd7fcf426e193d19d0ad87ef1d9a25c554dd9535be4c8e6d0e` |
| Normal boot 2 | address 57, five interfaces, stereo duplex 48-kHz/24-bit topology | `75c1038d76bfd418615fee9f5f5e130a7b18ccd01247181831f57371f2b2660e` |
| Stock version 2 | `version=2.61 raw=0x02610000` | `f368590f24b2f18bfd3a65c2080dda4c932202361cfc29efcf814ff293c80860` |
| Tone+Tap 2 | B+D; red/white/pink ring; exact protocol/product/inventory pass | `004a367f72536307d0e103dffa5a1eba1a32e1308d4b9073cc7e08f7dfde9559` |
| Post-recovery normal | address 59 and stock 2.61 reconfirmed | `e4e9ee3b477476d4b61501f9ad4a257090cc02bc672440cd2bb1b02cea34eecb` |

Both recovery inventories returned protocol `01 04 04 04`, product 10, image
IDs 0--5 at version `0x02610000`, target 4, and types `[2,3,2,2,6,6]`.
Both sessions ended with command 10 and left the device enumerated.

## Reverse-engineering basis

The native client is based on direct disassembly of the supplied Windows
updater, driver/interposer, firmware request dispatcher, and independently
checked Mac updater implementation. The evidence ledger records the exact
request-`0x68` transport, four-byte scalar boundaries, UUE command layouts,
image serialization, update lifecycle, and the negative live Begin result.
Key reproducible extracts are under `evidence/derived/updater/` and include
`uue-wire-commands.txt`, `uue-transactions.txt`, `uue-serialization.txt`,
`uue-state-machine.txt`, and `macos-updater-central-audit.md`.

No Begin or command-7 probe was repeated during either accepted installation,
and no custom firmware was transmitted before this gate completed.

## Gate conclusion

The Phase 1 install/rollback gate is proven. This permits Phase 2 static work
and, once its own exact changed-byte/runtime/storage-ABI gate is satisfied, a
future custom candidate. It does not waive any later monitor-host, integrity,
RecoveryCode-preservation, or firmware-side storage-binding requirement.
