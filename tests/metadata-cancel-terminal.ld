ENTRY(tt_metadata_cancel_terminal)
/* Observation stops and modeled atomic finish leaf, not production bindings. */
tt_metadata_cancel_finish_owned = 0x10001021;
tt_reader_task_loop_route = 0x10001041;
tt_reader_task_fault = 0x10001061;
tt_probe_flush_entry = 0x10001081;
SECTIONS {
 .terminal 0x1402c000 : { *(.cancel_terminal) }
 .worker 0x1402c100 : { *(.cancel_flush_worker) }
 ASSERT(SIZEOF(.terminal)<=128,"terminal too large")
 /DISCARD/ : { *(.ARM.attributes) *(.comment) }
}
