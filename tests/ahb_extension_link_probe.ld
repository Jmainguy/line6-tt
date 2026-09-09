/* Geometry experiment, not an installed-firmware linker script. */
ENTRY(tt_extension_link_probe)
SECTIONS {
    .probe_entry 0x1001731c : { KEEP(*(.probe_entry)) }
    .extension 0x200020a4 : {
        *(.text*)
        *(.rodata*)
        . = ALIGN(4);
        /* Explicit initialized byte makes the combined section PROGBITS;
           the BSS state must be present as zeros in the extracted payload. */
        BYTE(0)
        . = ALIGN(4);
        *(.data*)
        *(.bss*)
        *(COMMON)
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(ADDR(.probe_entry) + SIZEOF(.probe_entry) <= 0x10018000,
           "near veneer exceeds primary SRAM")
    ASSERT(ADDR(.extension) + SIZEOF(.extension) <= 0x20004000,
           "extension exceeds LPC1820 AHB bank")
}
