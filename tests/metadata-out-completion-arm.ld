/* Isolated harness; this code address overlaps the combined image. */
ENTRY(tt_metadata_out_completion_probe)
tt_metadata_takeover_state = 0x2000d48c;
tt_probe_submissions = 0x20003cac;
tt_probe_events = 0x2000384c;
tt_probe_bindings = 0x20003ccc;
tt_metadata_out_status = 0x2000d4f4;
SECTIONS {
 .text 0x1402d100 : { *(.out_completion_entry) *(.text* .rodata*) }
 ASSERT(SIZEOF(.text)<=0x2000,"isolated completion harness overflow")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
