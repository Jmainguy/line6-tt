/* Isolated connected execution. No combined placement or task patch. */
ENTRY(tt_reader_task_loop_route)
tt_reader_task_fault = 0x10001061;
tt_reader_task_stale = 0x10001081;
tt_stock_event_wait = 0x100010a1;
tt_stock_event_signal = 0x100010c1;
tt_event_epoch = 0x20003100;
SECTIONS {
 .route 0x1402d100 : { *(.task_loop_route) }
 ASSERT(SIZEOF(.route)<=0x100,"route overlaps task adapter")
 .task 0x1402d200 : { *(.event_task_entry) *(.event_task) }
 ASSERT(SIZEOF(.task)<=0x200,"task adapter overlaps pump")
 .pump 0x1402d400 : { *(.text* .rodata*) }
 ASSERT(ADDR(.pump)+SIZEOF(.pump)<=0x1402d800,"isolated pump overflow")
 .tail 0x1402d800 : { *(.task_tail_route) }
 ASSERT(SIZEOF(.tail)<=0x100,"tail overlaps guard")
 .guard 0x1402d900 : { *(.event_retire_guard) }
 ASSERT(ADDR(.guard)+SIZEOF(.guard)<=0x1402e000,"guard overflow")
 .events 0x20003000 : { *(.events_state) }
 ASSERT(SIZEOF(.events)==124,"event state ABI")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
