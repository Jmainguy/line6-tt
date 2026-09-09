ENTRY(tt_tca9536_diagnostic_agent)
SECTIONS {
    .agent 0x20002400 : {
        LONG(0x31544741); LONG(1); LONG(__agent_end - ADDR(.agent)); LONG(32);
        LONG(0x0001fc06); LONG(0); LONG(0); LONG(0);
        KEEP(*(.agent.entry)) *(.text*) *(.rodata*)
        __agent_end = .;
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(tt_tca9536_diagnostic_agent == 0x20002421,"TCA diagnostic entry mismatch")
    ASSERT(SIZEOF(.agent)<=0x1c00,"TCA diagnostic exceeds fixed window")
}
