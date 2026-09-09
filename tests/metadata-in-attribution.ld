/* Isolated execution only. No combined image allocation claimed. */
ENTRY(tt_status_attribution_provider)
SECTIONS {
 .text 0x1402e400 : { *(.in_attribution) *(.text* .rodata*) }
 ASSERT(SIZEOF(.text)<=0x400,"isolated IN attribution overflow")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
