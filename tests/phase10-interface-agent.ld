ENTRY(tt_phase10_interface)
SECTIONS {
  .agent 0x20002400 : {
    LONG(0x31544741); LONG(1); LONG(SIZEOF(.agent)); LONG(32); LONG(0x1df);
    LONG(0); LONG(0); LONG(0);
    KEEP(*(.agent.entry)) *(.text* .rodata*) *(.agent.runtime)
  }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) *(.bss*) }
  ASSERT(tt_phase10_interface == 0x20002421,"phase10 entry mismatch")
  ASSERT(SIZEOF(.agent) <= 0x1400,"phase10 agent overlaps reserved worker stack")
  ASSERT(ADDR(.agent) + SIZEOF(.agent) <= 0x20003800,"phase10 image crosses worker stack")
}
