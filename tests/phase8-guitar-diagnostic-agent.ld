ENTRY(tt_phase8_guitar_diagnostic)
SECTIONS {
  .agent 0x20002400 : {
    LONG(0x31544741); LONG(1); LONG(SIZEOF(.agent)); LONG(32); LONG(0x140);
    LONG(0); LONG(0); LONG(0);
    KEEP(*(.agent.entry)) *(.text* .rodata*)
  }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) }
  ASSERT(tt_phase8_guitar_diagnostic == 0x20002421,"diagnostic entry mismatch")
  ASSERT(SIZEOF(.agent) <= 0x400,"diagnostic exceeds bounded image")
}
