ENTRY(tt_phase8_model_worker)
SECTIONS {
  .agent 0x20002400 : {
    LONG(0x31544741); LONG(1); LONG(SIZEOF(.agent)); LONG(32); LONG(0x152);
    LONG(0); LONG(0); LONG(0);
    KEEP(*(.agent.entry)) *(.text* .rodata*) *(.agent.runtime)
  }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) *(.bss*) }
  ASSERT(tt_phase8_model_worker == 0x20002421,"model worker entry mismatch")
  ASSERT(SIZEOF(.agent) <= 0x1000,"model worker exceeds loader window")
}
