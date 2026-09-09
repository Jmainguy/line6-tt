/* Candidate gaps only; this does not establish stock SRAM ownership. */
ENTRY(tt_flash_metadata_admit_probe)
SECTIONS {
    .adapter 0x10089ef0 : { *(.metadata_adapter) *(.text*) *(.rodata*) }
    ASSERT(. <= 0x10089f78, "adapter overlaps aligned entry")
    .entry 0x10089f78 : { *(.metadata_entry) }
    ASSERT(. <= 0x1008a000, "entry exceeds second-local candidate gap")
    .snapshot 0x20003f2c : { *(.flash_metadata) }
    ASSERT(. <= 0x20004000, "snapshot exceeds first-AHB candidate gap")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
