SECTIONS {
    .loader_code 0x1001731c : {
        KEEP(*(.loader.code))
        *(.text*)
        *(.rodata*)
    }
    .loader_state 0x200020a4 : {
        KEEP(*(.loader.state))
        *(.bss*)
    }
    .agent 0x20002400 : {
        LONG(0x31544741);
        LONG(1);
        LONG(__agent_end - ADDR(.agent));
        LONG(32);
        LONG(7);
        LONG(0); LONG(0); LONG(0);
        KEEP(*(.agent.entry))
        *(.text.tt_noop_agent*)
        __agent_end = .;
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(tt_noop_agent == 0x20002421, "agent entry mismatch")
    ASSERT(SIZEOF(.loader_state) <= 92, "loader state budget exceeded")
    ASSERT(ADDR(.loader_code) + SIZEOF(.loader_code) <= 0x10018000,
           "loader code exceeds near SRAM")
    ASSERT(ADDR(.agent) + SIZEOF(.agent) <= 0x20004000,
           "agent exceeds AHB window")
}
