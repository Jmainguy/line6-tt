ENTRY(tt_noop_agent)
SECTIONS {
    .agent 0x20002400 : {
        LONG(0x31544741); /* AGT1 */
        LONG(1);          /* ABI */
        LONG(__agent_end - ADDR(.agent));
        LONG(32);         /* fixed entry offset */
        LONG(7);          /* capabilities */
        LONG(0); LONG(0); LONG(0);
        KEEP(*(.agent.entry))
        *(.text*)
        *(.rodata*)
        __agent_end = .;
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(tt_noop_agent == 0x20002421, "agent entry is not fixed Thumb address")
    ASSERT(SIZEOF(.agent) <= 0x1c00, "agent exceeds fixed AHB window")
}
