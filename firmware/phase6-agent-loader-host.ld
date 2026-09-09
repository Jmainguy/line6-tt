ENTRY(phase3_hook)
stock_request_1_resume = 0x1000b980;
stock_epilogue = 0x1000b9a8;
SECTIONS {
    .hook 0x1000b97c : { KEEP(*(.hook)) }
    .payload 0x1001731c : {
        KEEP(*(.payload))
        KEEP(*(.loader.code))
        KEEP(*(.payload.bridge))
        *(.text*)
        *(.rodata*)
    }
    .ahb_state 0x200020a4 : {
        KEEP(*(.payload.state))
        KEEP(*(.loader.state))
        *(.bss*)
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(SIZEOF(.hook) == 4, "unexpected request hook")
    ASSERT(ADDR(.payload) + SIZEOF(.payload) <= 0x10018000, "permanent payload exceeds near SRAM")
    ASSERT(SIZEOF(.ahb_state) == 604, "unexpected bridge plus loader state ABI")
    ASSERT(ADDR(.ahb_state) + SIZEOF(.ahb_state) <= 0x20002400,
           "permanent state overlaps volatile agent window")
}
