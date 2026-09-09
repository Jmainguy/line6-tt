/* Synthetic SPIFI placement for ABI testing, not a full-candidate allocation. */
ENTRY(tt_metadata_transmit_probe)
SECTIONS {
    .transmit 0x1402d400 : { *(.transmit) *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
