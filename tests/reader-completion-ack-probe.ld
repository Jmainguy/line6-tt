/* Isolated second USB-gap fit. Not a delivery or ownership assertion. */
ENTRY(tt_probe_completion_ack)
tt_probe_submissions = 0x20003cac;
tt_probe_events = 0x2000384c;
tt_probe_bindings = 0x20003ccc;
tt_probe_completion_publish = 0x10089c85;
SECTIONS {
    .probe 0x2000d880 : { *(.completion_ack) *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(. <= 0x2000dc00, "completion acknowledge exceeds second USB gap")
}
