/* Placement experiment ONLY. USB SRAM ownership/load delivery not approved. */
ENTRY(tt_probe_flush_entry)
tt_flush_epoch = 0x200023e8;
tt_probe_submissions = 0x20003cac;
tt_stock_cancel_sleep = 0x100168ad;
SECTIONS {
    .probe 0x2000d480 : { *(.text.entry) *(.text*) *(.rodata*) }
    .flush_state ALIGN(4) : { KEEP(*(.flush_state)) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(. <= 0x2000d800, "flush experiment exceeds USB gap")
}
