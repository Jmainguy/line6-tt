ENTRY(tt_i2c_probe_agent)
SECTIONS {
    .agent 0x20002400 : {
        LONG(0x31544741); LONG(1); LONG(__agent_end - ADDR(.agent)); LONG(32);
        LONG(0x0001fc06); LONG(0); LONG(0); LONG(0);
        KEEP(*(.agent.entry)) *(.text*) *(.rodata*)
        __agent_end = .;
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(tt_i2c_probe_agent == 0x20002421,"i2c probe entry mismatch")
    ASSERT(SIZEOF(.agent)<=0x1c00,"i2c probe agent exceeds fixed window")
}
