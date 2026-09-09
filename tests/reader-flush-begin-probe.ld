/* Isolated internal entry in remaining first-AHB space. Not delivered. */
ENTRY(tt_probe_flush_begin)
tt_probe_flush_state = 0x2000d694;
tt_probe_submissions = 0x20003cac;
SECTIONS {
    .probe 0x20003d74 : { *(.flush_begin) *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(. <= 0x20004000, "flush initializer exceeds remaining AHB")
}
