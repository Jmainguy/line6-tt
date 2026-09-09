ENTRY(tt_probe_stock_id_step)
tt_stock_id_step_resume = 0x10082292;
SECTIONS {
    .id_patch 0x10082288 : { KEEP(*(.id_patch)) }
    .probe 0x10089e34 : { KEEP(*(.text*)) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(SIZEOF(.id_patch) == 10, "ID step patch must cover exactly 10 bytes")
    ASSERT(ADDR(.probe) + SIZEOF(.probe) <= 0x1008a000, "ID hook bank overflow")
}
