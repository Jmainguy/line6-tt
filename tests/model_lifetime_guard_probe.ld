/* Synthetic emulator layout, not an installable firmware patch. */
ENTRY(tt_probe_model_intercept)
tt_probe_stock_root_init = 0x100832db;
tt_stock_model_resume = 0x10082bd9;
SECTIONS {
    .model_patch 0x10082bd4 : { *(.model_patch) }
    .probe 0x10089930 : { *(.text*) }
    .root_state 0x20002300 : { *(.root_state) }
    /DISCARD/ : { *(.ARM.exidx*) *(.comment) *(.ARM.attributes) }
}
