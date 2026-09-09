/* Candidate USB-bank gap; ownership/loader gates remain open. */
ENTRY(tt_flash_metadata_guard_probe)
tt_metadata_epoch = 0x200023e8;
tt_metadata_capture = 0x200023ec;
tt_flash_metadata_aligned_entry = 0x10089f79;
SECTIONS {
    .guard 0x2000d6b8 : { *(.metadata_guard) *(.text*) *(.rodata*) }
    ASSERT(. <= 0x2000d800, "metadata guard exceeds USB-bank candidate gap")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
