/* Isolated size/execution probe, not a complete candidate allocation. */
ENTRY(tt_metadata_cancel_retire_probe)
tt_metadata_publication = 0x20003ff8;
tt_metadata_epoch = 0x200023e8;
tt_probe_submissions = 0x20003cac;
tt_probe_events = 0x2000384c;
tt_probe_bindings = 0x20003ccc;
tt_metadata_observer_state = 0x10017fd0;
tt_probe_flush_state = 0x2000d694;
tt_metadata_original_status = 0x2000d480;
tt_metadata_takeover_state = 0x2000d48c;
tt_stock_ep0_writers = 0x2000d4cc;
SECTIONS {
    .text 0x1402ec00 : { *(.text* .rodata*) }
    ASSERT(ADDR(.text)+SIZEOF(.text)<=0x14030000,"retirement exceeds candidate end")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
