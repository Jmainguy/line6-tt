/* Offline data-placement experiment. Not the installed build configuration. */
ENTRY(phase3_hook)
stock_request_1_resume = 0x1000b980;
stock_epilogue = 0x1000b9a8;
SECTIONS {
    .hook 0x1000b97c : { KEEP(*(.hook)) }
    /* Consume this input section before the near payload. */
    .ahb_state 0x200020a4 : {
        KEEP(*(.payload.state))
        . = ALIGN(4);
        KEEP(*(.bss*))
    }
    .payload 0x1001731c : {
        KEEP(*(.payload))
        KEEP(*(.payload.monitor))
        KEEP(*(.payload.bridge))
        KEEP(*(.text*))
        KEEP(*(.rodata*))
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(ADDR(.payload) + SIZEOF(.payload) <= 0x10018000,
           "near code exceeds LPC1820 local SRAM")
    ASSERT(ADDR(.ahb_state) + SIZEOF(.ahb_state) <= 0x20004000,
           "bridge state exceeds AHB candidate bank")
}
