ENTRY(tt_probe_flush_begin_entry)
tt_probe_flush_begin_task = 0x20003e8d;
SECTIONS {
    .probe 0x20003f0c : { *(.flush_begin_entry) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(. <= 0x20004000, "flush initialization entry overflow")
}
