# Expansion instead of further shrinking

2026-08-31. This is an **offline candidate-layout assessment**, not a map of
installed firmware or permission to overwrite memory.

## Fresh build result

Rebuilt with `bash tools/build_ahb_state_probe.sh
--with-spifi-metadata-task-entry`. Inspected allocated sections using
`llvm-readelf -SW /tmp/tt-ahb-state-probe.o0LdYO/ahb-state.elf`.
All ranges below are half-open. Gaps are between candidate sections; they
are not independent proof of stock non-use.

| Candidate area | Address range | Largest remaining contiguous gap |
| --- | --- | ---: |
| First local SRAM tail | 1001731c..10018000 | 24 bytes |
| Second local SRAM tail | 10089930..1008a000 | 6 bytes |
| First AHB SRAM tail | 200020a4..20004000 | 20 bytes |
| USB SRAM lower candidate gap | 2000d480..2000d800 | 72 bytes |
| USB SRAM upper candidate gap | 2000d880..2000dc00 | 44 bytes |
| External SPIFI flash candidate | 1402d100..14030000 | **8,410 bytes** |

Flash contains 2,586 section bytes in this build. Its 12,032-byte candidate
extent has 9,446 bytes of total gaps, including the 8,410-byte contiguous
suffix at 1402df26..14030000. A four-byte-aligned allocation starts at
1402df28 and has **8,408 bytes** available in the linker geometry.

The earlier 1,744-byte second-SRAM tail and 8,028-byte AHB tail are **not
additional to this table**: this candidate already occupies almost all of
them. The LPC1820's 20004000..2000c000 hole and SRAM bit-band aliases do not
provide additional storage. Stock stacks, DMA buffers and descriptor index
envelopes must remain excluded, not counted as free based on file padding.

## Practical expansion route

Follow-up implemented: `--with-spifi-metadata-flush` now relocates the flush
helper to a separate flash slot at 1402e000..1402e21e, alongside the metadata
components. It reclaims 532 contiguous candidate SRAM bytes without changing
any other extracted binary. Deterministic comparison and the three-layout
ARM capture-chain tests pass (235 tests). This newer variant has 7,648 bytes
of four-byte-aligned contiguous flash suffix, rather than the baseline
8,408 in the table above. Installation gates remain open; see the newest
entry in `PHASE6-ADDITIONAL-MEMORY.md`.

1. Prefer external flash for additional code and immutable tables. Keep
   mutable state and audio/USB DMA buffers in SRAM.
2. If more data RAM is needed, relocate selected existing code to flash.
   The first-AHB candidate currently contains **6,948 executable bytes**;
   its `.ahb_code` section alone is **4,490 bytes** at
   20002400..2000358a. These are relocation targets to evaluate, not RAM
   already freed. Long-call veneers, literal reach, execution timing and
   interrupt/flash dependencies must be checked on the rebuilt result.
3. Start with task-level, non-time-critical routines. Preserve flash writer,
   mode-switch and required interrupt paths in SRAM while flash cannot be
   fetched. Do not move the whole AHB code section blindly.
4. Close external-flash delivery/recovery before installation: establish U6
   capacity and sector ownership, actual mapped execution availability,
   erase/program behavior, and recovery for an interrupted update. Updating
   the SD secondary image alone previously did not install it into U6.

The existing isolated `--with-spifi-flush` experiment already demonstrated
a 532-byte SRAM-code relocation (542 bytes with its flash veneer). It is an
alternative layout that conflicts with the current observer's flash address;
it cannot simply be combined without assigning distinct placements.

The SD card's 4 GB can hold assets or staged firmware, but does not increase
working SRAM. Loading an overlay from it would still require a reserved RAM
window and a loader, and cannot solve concurrent buffer needs by itself.

## Evidence and limits

Hardware extents and stock users: `PHASE6-ADDITIONAL-MEMORY.md`, local NXP
UM10430, `tools/scan_alternate_sram.py`, `tools/ahb_bank_layout.py`, and
`tools/inventory_usb_sram.py`. Link geometry:
`tests/phase6-ahb-code-link-probe.ld`. Flash format experiments:
`tools/probe_spifi_tail.py` and `tools/analyze_spifi_footprint.py`.

Fresh linking proves fit, not safe runtime ownership, successful hardware
execution, or installation. No firmware placement was changed, and no TT
requests, resets, flash writes or SD writes were performed for this audit.
