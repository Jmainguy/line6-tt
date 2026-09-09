ENTRY(tt_metadata_out_poll)
tt_metadata_out_observer = 0x2000d4dc;
tt_probe_submissions = 0x20003cac;
tt_metadata_takeover_state = 0x2000d48c;
tt_metadata_epoch = 0x200023e8;
tt_stock_ep0_writers = 0x2000d4cc;
SECTIONS {
 .out_poll_core 0x1402d8a0 : { *(.out_poll_core) }
 .out_poll_entry 0x1402ea20 : { *(.out_poll_entry) }
 .out_poll_util 0x1402ef10 : { *(.text* .rodata*) }
 ASSERT(SIZEOF(.out_poll_core)<=0x160,"poll core overlaps accounting")
 ASSERT(SIZEOF(.out_poll_entry)<=0xe0,"poll entry overlaps worker")
 ASSERT(SIZEOF(.out_poll_util)<=0xf0,"poll utilities overlap status capture")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
