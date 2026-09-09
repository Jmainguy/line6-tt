/* Isolated callback footprint, not a complete-candidate placement. */
ENTRY(tt_metadata_io_read)
SECTIONS {
    .metadata_io 0x1402dd00 : { *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
