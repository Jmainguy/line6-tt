/* Vacated range in the opt-in SPIFI-flush build ONLY; not installed. */
ENTRY(tt_flash_metadata_probe)
SECTIONS {
    .probe 0x2000d480 : { *(.flash_metadata) *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(. <= 0x2000d694, "metadata probe exceeds vacated candidate range")
}
