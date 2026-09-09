ENTRY(tt_probe_reply_intercept)
tt_stock_reply_resume = 0x10082fec;
tt_stock_reply_done = 0x1008301c;
SECTIONS {
    .reply_patch 0x10082fe8 : { KEEP(*(.reply_patch)) }
    .probe 0x10089e5c : { KEEP(*(.text*)) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(SIZEOF(.reply_patch) == 4, "reply patch size")
    ASSERT(ADDR(.probe) + SIZEOF(.probe) <= 0x1008a000, "reply probe overflow")
}
