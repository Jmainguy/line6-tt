/* Isolated execution: next-loop and fault remain observation stops. */
ENTRY(tt_reader_task_tail_route)
tt_reader_task_loop_route = 0x10001041;
tt_reader_task_fault = 0x10001061;
tt_probe_events = 0x20003000;
SECTIONS {
 .tail 0x1402d100 : { *(.task_tail_route) }
 ASSERT(SIZEOF(.tail)<=0x100,"tail overlaps retire guard")
 .guard 0x1402d200 : { *(.event_retire_guard) *(.text* .rodata*) }
 ASSERT(SIZEOF(.guard)<=0x200,"isolated guard overflow")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
