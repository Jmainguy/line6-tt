/* Offline fit only. No stock hook, flash delivery, or runtime ownership proof. */
ENTRY(tt_probe_flush_entry)
tt_flush_epoch = 0x200023e8;
tt_probe_submissions = 0x20003cac;
tt_stock_cancel_sleep = 0x100168ad;
SECTIONS {
    .probe 0x1402d100 : { *(.text.entry) *(.text*) *(.rodata*) }
    ASSERT(. <= 0x14030000, "flush code exceeds main flash extension")
    /* Same state slot as the combined USB-gap variant; not new free RAM. */
    .flush_state 0x2000d694 : { KEEP(*(.flush_state)) }
    ASSERT(SIZEOF(.flush_state) == 36, "unexpected flush state size")
    ASSERT(. <= 0x2000d6b8, "flush state exceeds existing candidate slot")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
