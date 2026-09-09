/* Synthetic ELF only: not a loader image, nor approved memory placement. */
ENTRY(tt_probe_fixed_hook)
tt_stock_fixed_resume = 0x100824d0;
tt_stock_streamed_resume = 0x100824fe;
tt_stock_notification_resume = 0x1008257e;
SECTIONS {
    .fixed_patch 0x100824cc : { KEEP(*(.fixed_patch)) }
    .streamed_patch 0x100824fa : { KEEP(*(.streamed_patch)) }
    .notification_patch 0x1008257a : { KEEP(*(.notification_patch)) }
    .probe 0x10089930 : { KEEP(*(.text*)) }
    .frame_state 0x200022e4 : { KEEP(*(.frame_state)) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(SIZEOF(.fixed_patch) == 4, "fixed patch size")
    ASSERT(SIZEOF(.streamed_patch) == 4, "streamed patch size")
    ASSERT(SIZEOF(.notification_patch) == 4, "notification patch size")
    ASSERT(ADDR(.probe) + SIZEOF(.probe) <= 0x1008a000, "probe bank overflow")
    ASSERT(SIZEOF(.frame_state) == 0 || SIZEOF(.frame_state) == 12, "frame state size")
    ASSERT(ADDR(.frame_state) + SIZEOF(.frame_state) <= 0x20004000, "state overflow")
}
