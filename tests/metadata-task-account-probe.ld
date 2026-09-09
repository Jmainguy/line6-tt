/* Isolated code; state symbols match the current full transmit candidate. */
ENTRY(tt_metadata_task_account_probe)
tt_metadata_publication = 0x20003ff8;
tt_metadata_epoch = 0x200023e8;
tt_metadata_capture = 0x200023ec;
tt_probe_submissions = 0x20003cac;
tt_metadata_observer_state = 0x10017fd0;
SECTIONS {
    .task_account 0x1402da00 : { *(.task_account) *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
