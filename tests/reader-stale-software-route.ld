/* Offline stale software route; fault and next-loop are observation stops. */
ENTRY(tt_reader_task_stale)
tt_reader_task_loop_route = 0x10001041;
tt_reader_task_fault = 0x10001061;
tt_probe_events = 0x20003000;
tt_event_epoch = 0x20003100;
SECTIONS {
 .route 0x1402d100 : { *(.task_stale_route) }
 .guard 0x1402d200 : { *(.stale_software_guard) *(.text* .rodata*) }
 ASSERT(SIZEOF(.route)<=0x100,"stale route overlap")
 ASSERT(SIZEOF(.guard)<=0x200,"stale guard overflow")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
