ENTRY(tt_usb_gap_sentinel_agent)
SECTIONS {
    .agent 0x20002400 : {
        LONG(0x31544741); LONG(1); LONG(__agent_end - ADDR(.agent)); LONG(32);
        LONG(0x00000001); LONG(0); LONG(0); LONG(0);
        KEEP(*(.agent.entry)) *(.text*) *(.rodata*) *(.bss*)
        __agent_end = .;
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(tt_usb_gap_sentinel_agent == 0x20002421,"gap sentinel entry mismatch")
    ASSERT(SIZEOF(.agent)<=0x1c00,"gap sentinel exceeds fixed window")
}
