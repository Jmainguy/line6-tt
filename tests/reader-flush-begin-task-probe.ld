/* Isolated admission adapter, after the combined initializer. */
ENTRY(tt_probe_flush_begin_task)
tt_probe_flush_begin = 0x20003d75;
tt_flush_epoch = 0x200023e8;
SECTIONS {
    .probe 0x20003e8c : { *(.flush_begin_task) *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(. <= 0x20004000, "flush task admission overflow")
}
