/* Isolated cost probe in remaining AHB space, NOT a combined firmware. */
ENTRY(tt_probe_cancel_task_entry)
tt_stock_cancel_sleep = 0x100168ad;
SECTIONS {
  . = 0x200033fc;
  .probe : { *(.text.entry) *(.text*) *(.rodata*) }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
  ASSERT(. <= 0x20004000, "cancellation probe exceeds remaining AHB")
}
