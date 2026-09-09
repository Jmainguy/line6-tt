/* Isolated route, not combined allocation or production handlers. */
ENTRY(tt_reader_task_loop_route)
tt_probe_event_task_entry = 0x10001041;
tt_reader_task_fault = 0x10001061;
tt_reader_task_stale = 0x10001081;
SECTIONS {
 .text 0x1402d100 : { *(.task_loop_route) }
 ASSERT(SIZEOF(.text)<=0x100,"task loop route exceeds isolated slot")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
