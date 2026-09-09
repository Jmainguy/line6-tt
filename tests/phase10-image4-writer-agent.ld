ENTRY(tt_phase10_image4_writer)
SECTIONS {
  .agent 0x20002400 : {
    LONG(0x31544741); LONG(1); LONG(SIZEOF(.agent)); LONG(32); LONG(0x402);
    LONG(0); LONG(0); LONG(0);
    KEEP(*(.agent.entry)) *(.text* .rodata* .data*) *(.agent.runtime)
  }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) *(.bss*) }
  ASSERT(tt_phase10_image4_writer == 0x20002421,"image4 writer entry mismatch")
  ASSERT(ADDR(.agent) + SIZEOF(.agent) <= 0x20004000,"image4 writer exceeds loader window")
}
