/* Isolated spare-AHB fit, not loader-compatible combined firmware. */
ENTRY(tt_probe_event_post_entry)
tt_stock_event_signal = 0x100165cf;
tt_stock_event_wait = 0x1001657b;
SECTIONS {
    . = 0x200035a0;
    .probe : { *(.text.entry) *(.text*) *(.rodata*) }
    .events_state ALIGN(4) : { KEEP(*(.events_state)) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(. <= 0x20004000, "event pump exceeds remaining AHB")
}
