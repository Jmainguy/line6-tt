/* Isolated execution address; overlaps existing combined observer/transmitter.
 * Not a placement proposal or installable layout. */
ENTRY(tt_metadata_transfer_finish_probe)
tt_metadata_epoch = 0x200023e8;
tt_probe_submissions = 0x20003cac;
tt_probe_events = 0x2000384c;
tt_probe_bindings = 0x20003ccc;
tt_reader_task_loop_route = 0x10001041;
tt_reader_task_fault = 0x10001061;
SECTIONS {
 .text 0x1402d100 : { *(.finish_entry) *(.text* .rodata*) }
 ASSERT(SIZEOF(.text)<=0x2000,"isolated harness range exceeded")
 .terminal 0x1402f800 : { *(.finish_task_terminal) }
 ASSERT(SIZEOF(.terminal)<=0x100,"isolated terminal range exceeded")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
