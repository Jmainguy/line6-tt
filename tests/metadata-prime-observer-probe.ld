/* Isolated synthetic addresses, not a full-candidate placement. */
ENTRY(tt_observer_step_probe)
SECTIONS {
    .begin 0x10008000 : { *(.observer_begin) }
    .step ALIGN(4) : { *(.observer_step) }
    .helpers ALIGN(4) : { *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
