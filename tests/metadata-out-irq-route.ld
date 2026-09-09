/* All new addresses are harness placement, not combined-image allocation. */
tt_out_irq_dispatch = 0x10001021;
tt_out_irq_contain = 0x10001061;
ENTRY(tt_out_irq_route)
SECTIONS {
 .out_irq_veneer 0x10001040 : { *(.out_irq_veneer) }
 .out_irq_patch 0x100120d4 : { *(.out_irq_patch) }
 .out_irq_route 0x1402d100 : { *(.out_irq_route) }
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
