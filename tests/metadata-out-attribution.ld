/* Isolated execution only. All ownership records are supplied by --defsym so
 * this same object can be proved against historical and retained layouts. */
ENTRY(tt_out_irq_attribution)
SECTIONS {
 .text 0x1402e400 : { *(.out_attribution_entry) *(.text* .rodata*) }
 ASSERT(SIZEOF(.text)<=0x400,"isolated OUT attribution overflow")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
