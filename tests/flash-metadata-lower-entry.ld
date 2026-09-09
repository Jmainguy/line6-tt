ENTRY(tt_flash_metadata_lower_entry)
tt_flash_metadata_result_probe = 0x2000d791;
tt_flash_metadata_claim_branch = 0x10089fb1;
SECTIONS {
    .lower 0x20003f98 : { *(.metadata_lower_entry) }
    ASSERT(. <= 0x20004000, "metadata lower entry exceeds AHB candidate gap")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
