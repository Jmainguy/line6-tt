ENTRY(tt_flash_metadata_result_probe)
tt_flash_metadata_guard_probe = 0x2000d6b9;
SECTIONS {
    .result 0x2000d790 : { *(.metadata_result) *(.text*) *(.rodata*) }
    ASSERT(. <= 0x2000d800, "metadata result exceeds candidate gap")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
