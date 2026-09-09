ENTRY(tt_metadata_out_status_probe)
tt_metadata_takeover_state = 0x2000d48c;
tt_probe_submissions = 0x20003cac;
tt_metadata_original_status = 0x2000d480;
tt_metadata_epoch = 0x200023e8;
tt_metadata_capture = 0x200023ec;
tt_metadata_out_owner = 0x2000d4d4;
tt_stock_ep0_writers = 0x2000d4cc;
tt_metadata_out_observer = 0x2000d4dc;
SECTIONS {
    .text 0x1402fa00 : { *(.out_status_entry) *(.text* .rodata*) }
    ASSERT(SIZEOF(.text)<=0x600,"OUT status exceeds remaining flash")
    /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
