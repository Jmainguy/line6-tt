/* Isolated fit only: not a full-candidate allocation or flash image. */
ENTRY(tt_metadata_completion_probe)
tt_metadata_publication = 0x20003ff8;
tt_metadata_epoch = 0x200023e8;
tt_metadata_capture = 0x200023ec;
tt_probe_submissions = 0x20003cac;
tt_probe_events = 0x2000384c;
tt_probe_bindings = 0x20003ccc;
tt_metadata_observer_state = 0x10017fd0;
/* Isolated storage in the reclaimed flash-flush SRAM interval. No installed
 * capture hook initializes this record yet. */
tt_metadata_original_status = 0x2000d480;
/* Harness destinations, not installed lifecycle bindings. */
tt_metadata_stock_phase3_return = 0x10012f23;
PROVIDE(tt_metadata_cancel_continuation = 0x10001021);
PROVIDE(tt_metadata_cancel_result = 0x10001021);
tt_metadata_cancel_terminal = 0x10001021;
PROVIDE(tt_probe_flush_state = 0x2000d694);
tt_flush_epoch = 0x200023e8;
tt_stock_cancel_sleep = 0x100168ad;
SECTIONS {
    .completion_patch 0x10012f1c : { *(.completion_patch) }
    .completion_veneer 0x10017fe8 : { *(.completion_veneer) }
    ASSERT(SIZEOF(.completion_patch)==0 || SIZEOF(.completion_patch)==4,
        "stock completion patch must replace exactly four bytes")
    ASSERT(SIZEOF(.completion_veneer)==0 || SIZEOF(.completion_veneer)==8,
        "completion veneer must be eight bytes")
    ASSERT(ADDR(.completion_veneer)+SIZEOF(.completion_veneer)<=0x10018000,
        "completion veneer exceeds local SRAM")
    .flush_state 0x2000d694 : AT(0x2000d694) { *(.flush_state) }
    ASSERT(SIZEOF(.flush_state)==0 || SIZEOF(.flush_state)==36, "flush state ABI")
    .cancel_flush 0x1402e000 : AT(0x1402e000) { *-flush-entry.o(.text*) *-flush.o(.text* .rodata*) }
    ASSERT(ADDR(.cancel_flush)+SIZEOF(.cancel_flush)<=0x1402e300,"flush overlaps decision")
    .completion_decision 0x1402e300 : AT(0x1402e300) { *(.completion_decision) *(EXCLUDE_FILE (*-init.o *-flush.o *-flush-entry.o) .text* .rodata*) }
    ASSERT(SIZEOF(.completion_decision) <= 0x1d00, "completion exceeds flash candidate")
    .completion_route 0x1402e600 : { *(.completion_route) }
    ASSERT(ADDR(.completion_decision)+SIZEOF(.completion_decision)<=0x1402e600,
        "decision overlaps route")
    .cancel_init 0x1402e700 : { *(.cancel_init) *-init.o(.text* .rodata*) }
    ASSERT(ADDR(.completion_route)+SIZEOF(.completion_route)<=0x1402e700,
        "route overlaps cancellation initializer")
    .cancel_init_entry 0x1402ea00 : { *(.cancel_init_entry) }
    ASSERT(ADDR(.cancel_init)+SIZEOF(.cancel_init)<=0x1402ea00,
        "initializer overlaps aligned entry")
    ASSERT(ADDR(.cancel_init_entry)+SIZEOF(.cancel_init_entry)<=0x14030000,
        "cancellation entry exceeds flash candidate")
    .cancel_flush_worker 0x1402eb00 : { *(.cancel_flush_worker) }
    ASSERT(ADDR(.cancel_init_entry)+SIZEOF(.cancel_init_entry)<=0x1402eb00,
        "initializer entry overlaps worker")
    ASSERT(ADDR(.cancel_flush_worker)+SIZEOF(.cancel_flush_worker)<=0x14030000,
        "worker exceeds flash candidate")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
