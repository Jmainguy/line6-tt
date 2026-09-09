/* Isolated fit only; existing objects are references, not copied state. */
ENTRY(tt_probe_completion_publish)
tt_probe_submissions = 0x20003cac;
tt_probe_events = 0x2000384c;
SECTIONS {
    .probe 0x20003ccc : { *(.text*) *(.rodata*) }
    .completion_state ALIGN(4) : { KEEP(*(.completion_state)) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(. <= 0x20004000, "completion binding exceeds spare AHB")
}
