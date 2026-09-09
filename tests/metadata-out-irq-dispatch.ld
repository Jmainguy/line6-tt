/* Harness code addresses and explicit unresolved-behavior bindings. */
PROVIDE(tt_probe_event_signal_internal = 0x100010a1);
tt_stock_event_signal = 0x100165cf;
tt_stock_event_wait = 0x1001657b;
tt_stock_fault_sleep = 0x100168ad;
/* Historical isolated-fixture bindings. Combined builds resolve these names
 * to their actual allocated objects instead of these addresses. */
tt_metadata_takeover_state = 0x2000d48c;
tt_stock_ep0_writers = 0x2000d4cc;
tt_metadata_out_owner = 0x2000d4d4;
tt_metadata_out_observer = 0x2000d4dc;
tt_probe_submissions = 0x20003cac;
tt_probe_events = 0x2000384c;
tt_probe_bindings = 0x20003ccc;
tt_metadata_out_status = 0x2000d4f4;
tt_metadata_out_fault_state = 0x2000d500;
tt_metadata_fault_drain_state = 0x2000d51c;
tt_metadata_fault_receipt = 0x2000d56c;
tt_metadata_epoch = 0x200023e8;
ENTRY(tt_out_irq_route)
SECTIONS {
 .out_irq_veneer 0x10001040 : { KEEP(*(.out_irq_veneer)) }
 .out_irq_patch 0x100120d4 : { KEEP(*(.out_irq_patch)) }
 .out_irq_route 0x1402d100 : { KEEP(*(.out_irq_route)) }
 .out_dispatch 0x1402d200 : { *(.out_dispatch_entry) *(.out_contain_entry) KEEP(*(.out_fault_service_entry)) *metadata_out_irq_dispatch_arm.c.o(.text* .rodata*) }
 .wake_adapter 0x1402e000 : { *reader_event_pump_arm_probe.c.o(.text* .rodata*) }
 .out_attribution 0x1402e400 : { *(.out_attribution_entry) *metadata_out_attribution_arm.c.o(.text* .rodata*) }
 /* Diagnostic entry is retained only by an explicit -u in probe builds. */
 .fault_drain 0x1402e800 : { *(.fault_drain_entry) *metadata_fault_drain_arm.c.o(.text* .rodata*) }
 .shared_submission 0x1402e800 : { *metadata_shared_submission.c.o(.text* .rodata*) }
 ASSERT(SIZEOF(.shared_submission)==0 || SIZEOF(.fault_drain)==0,"shared validation overlaps diagnostic drain")
 ASSERT(SIZEOF(.shared_submission)<=0x800,"shared validation overflow")
 .shared_flush 0x1402e880 : { *metadata_shared_flush.c.o(.text* .rodata*) }
 ASSERT(SIZEOF(.shared_flush)==0 || SIZEOF(.fault_drain)==0,"shared flush overlaps diagnostic drain")
 ASSERT(SIZEOF(.shared_submission)<=0x80,"shared validator overlaps shared flush")
 ASSERT(ADDR(.shared_flush)+SIZEOF(.shared_flush)<=0x1402f000,"shared flush overflow")
 .shared_controller 0x1402ea00 : { *metadata_shared_controller.c.o(.text* .rodata*) }
 ASSERT(SIZEOF(.shared_controller)==0 || SIZEOF(.fault_drain)==0,"shared controller overlaps diagnostic drain")
 ASSERT(ADDR(.shared_flush)+SIZEOF(.shared_flush)<=0x1402ea00,"shared flush overlaps controller")
 ASSERT(ADDR(.shared_controller)+SIZEOF(.shared_controller)<=0x1402f000,"shared controller overflow")
 .fault_retire 0x1402f300 : { KEEP(*(.fault_retire_entry)) *metadata_fault_retire_arm.c.o(.text* .rodata*) }
 .fault_turn 0x1402ff80 : { KEEP(*(.fault_turn_entry)) }
 ASSERT(SIZEOF(.out_irq_route)<=0x100,"route overlaps dispatch")
 ASSERT(SIZEOF(.out_dispatch)<=0xe00,"isolated dispatcher overflow")
 ASSERT(SIZEOF(.wake_adapter)<=0x400,"isolated wake overflow")
 ASSERT(SIZEOF(.out_attribution)<=0x400,"isolated attribution overflow")
 ASSERT(SIZEOF(.fault_drain)<=0x800,"isolated fault drain overflow")
 ASSERT(SIZEOF(.fault_retire)<=0xc80,"isolated fault retirement overflow")
 ASSERT(SIZEOF(.fault_turn)<=0x80,"isolated fault task turn overflow")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
