/* Targets pinned to the unchanged combined lower-hook build. */
ENTRY(tt_flash_metadata_claim_branch)
tt_metadata_stock_epilogue = 0x1000b9a9;
tt_metadata_legacy_custom = 0x10017343;
SECTIONS {
    .branch 0x10089fb0 : { *(.metadata_claim_branch) }
    ASSERT(. <= 0x1008a000, "metadata claim branch exceeds candidate gap")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
