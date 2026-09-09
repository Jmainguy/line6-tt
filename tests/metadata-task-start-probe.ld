/* Offline composed path at candidate addresses, not installed code. */
ENTRY(tt_metadata_task_start_probe)
tt_metadata_publication = 0x20003ff8;
tt_metadata_epoch = 0x200023e8;
tt_metadata_capture = 0x200023ec;
tt_probe_submissions = 0x20003cac;
tt_metadata_observer_state = 0x10017fd0;
SECTIONS {
    .transmit 0x1402d400 : { *(.transmit) *metadata_transmit.o(.text* .rodata*) }
    ASSERT(. <= 0x1402da00,"transmit overlaps accounting")
    .task_account 0x1402da00 : { *(.task_account) *metadata_task_account.o(.text* .rodata*) }
    ASSERT(. <= 0x1402dc00,"accounting overlaps start")
    .task_start 0x1402dc00 : { *(.task_start) *metadata_task_start.o(.text* .rodata*) }
    ASSERT(. <= 0x14030000,"start exceeds candidate tail")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
