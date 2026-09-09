/* Standalone ABI probe only, not a complete firmware or loader mapping.
 * Addresses avoid the current session-core sections; joint linkage pending.
 */
ENTRY(tt_probe_setup_intercept)
tt_stock_setup_resume = 0x100120a1;
SECTIONS {
    .setup_patch 0x1001209c : { KEEP(*(.setup_patch)) }
    .setup_hook 0x10017ea0 : { KEEP(*(.setup_hook)) }
    .setup_helper 0x20002f00 : { KEEP(*(.text*)) KEEP(*(.rodata*)) }
    .setup_state 0x20003ffc (NOLOAD) : { KEEP(*(.bss*)) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(ADDR(.setup_hook)+SIZEOF(.setup_hook)<=0x10018000,"near overflow")
    ASSERT(ADDR(.setup_helper)+SIZEOF(.setup_helper)<=0x20003ffc,"AHB overflow")
    ASSERT(SIZEOF(.setup_state)==4,"epoch layout")
}
