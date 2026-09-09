/* Isolated harness address; not combined placement. */
ENTRY(tt_metadata_fault_drain_probe)
SECTIONS {
 .text 0x1402d100 : { *(.fault_drain_entry) *(.text* .rodata*) }
 ASSERT(SIZEOF(.text)<=0x2000,"isolated drain overflow")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
