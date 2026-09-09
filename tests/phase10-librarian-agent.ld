ENTRY(tt_phase10_librarian)
SECTIONS {
  .agent 0x20002400 : {
    LONG(0x31544741); LONG(1); LONG(SIZEOF(.agent)); LONG(32); LONG(0x302);
    LONG(0); LONG(0); LONG(0);
    KEEP(*(.agent.entry)) *(.text* .rodata* .data*) *(.agent.runtime)
  }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) *(.bss*) }
  ASSERT(tt_phase10_librarian == 0x20002421,"librarian entry mismatch")
  ASSERT(ADDR(.agent) + SIZEOF(.agent) <= 0x20003800,"librarian agent overlaps worker stack")
}
