/* Offline AHB instruction-fetch candidate. Hardware acceptance still required. */
ENTRY(phase3_hook)
stock_request_1_resume = 0x1000b980;
stock_epilogue = 0x1000b9a8;
SECTIONS {
    .hook 0x1000b97c : { KEEP(*(.hook)) }
    .ahb_state 0x200020a4 : AT(0x200020a4) {
        KEEP(*(.payload.state))
        . = ALIGN(4);
        KEEP(*(.bss*))
    }
    .ahb_monitor 0x200022c8 : AT(0x200022c8) { KEEP(*(.payload.monitor)) }
    .payload 0x1001731c : AT(0x1001731c) {
        KEEP(*(.payload))
        KEEP(*(.payload.bridge))
        KEEP(*(.text*))
        KEEP(*(.rodata*))
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(SIZEOF(.ahb_state) == 548, "unexpected bridge state ABI")
    ASSERT(ADDR(.ahb_state) + SIZEOF(.ahb_state) == ADDR(.ahb_monitor), "noncontiguous AHB layout")
    ASSERT(SIZEOF(.ahb_monitor) > 0, "missing AHB monitor")
    ASSERT(ADDR(.ahb_monitor) + SIZEOF(.ahb_monitor) <= 0x20004000, "AHB code overflow")
    ASSERT(ADDR(.payload) + SIZEOF(.payload) <= 0x10018000, "near code overflow")
}
