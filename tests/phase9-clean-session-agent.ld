ENTRY(tt_phase9_clean_session)
SECTIONS {
  .agent 0x20002400 : {
    LONG(0x31544741); LONG(1); LONG(SIZEOF(.agent)); LONG(32); LONG(0x172);
    LONG(0); LONG(0); LONG(0);
    KEEP(*(.agent.entry)) *(.text* .rodata*) *(.agent.runtime)
  }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) *(.bss*) }
  ASSERT(tt_phase9_clean_session == 0x20002421,"clean session entry mismatch")
  ASSERT(SIZEOF(.agent) <= 0x1c00,"clean session exceeds loader window")
}
