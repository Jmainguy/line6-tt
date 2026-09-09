SECTIONS {
    .loader_state 0x200020a4 : {
        KEEP(*(.loader.state))
        *(.bss*)
    }
    .loader_code 0x1001731c : {
        KEEP(*(.loader.code))
        *(.text*)
        *(.rodata*)
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(SIZEOF(.loader_state) <= 92, "loader state budget exceeded")
    ASSERT(ADDR(.loader_state) + SIZEOF(.loader_state) <= 0x20002100,
           "loader state exceeds reserved AHB prefix")
    ASSERT(ADDR(.loader_code) + SIZEOF(.loader_code) <= 0x10018000,
           "loader code exceeds near SRAM")
}
