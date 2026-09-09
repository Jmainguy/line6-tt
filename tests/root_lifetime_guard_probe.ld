/* Synthetic execution-test addresses, not an approved installed layout. */
ENTRY(tt_probe_guarded_root_init)
tt_probe_stock_root_init = 0x100832db;
SECTIONS {
    .probe 0x10089930 : { *(.text*) }
    .root_state 0x20002300 : { *(.root_state) }
    /DISCARD/ : { *(.ARM.exidx*) *(.comment) *(.ARM.attributes) }
}
