ENTRY(tt_metadata_takeover_probe)
tt_metadata_takeover_state = 0x2000d48c;
tt_probe_submissions = 0x20003cac;
tt_metadata_epoch = 0x200023e8;
tt_stock_ep0_writers = 0x2000d4cc;
tt_probe_events = 0x2000384c;
tt_probe_bindings = 0x20003ccc;
tt_takeover_acknowledged = 0x2000d4d0;
SECTIONS {
    .text 0x1402f300 : { *(.takeover_entry) *(.text* .rodata*) }
    ASSERT(SIZEOF(.text)<=0xc00,"takeover exceeds remaining flash")
    /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
