/* Isolated fit after the current event retirement section. NOT a flasher input. */
ENTRY(tt_probe_submission_reserve)
tt_submission_epoch = 0x200023e8;
SECTIONS {
    .probe 0x20003aa8 : { *(.text*) *(.rodata*) }
    .submission_state ALIGN(4) : { KEEP(*(.submission_state)) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(. <= 0x20004000, "submission core exceeds spare AHB")
}
