ENTRY(phase3_hook)
stock_request_1_resume = 0x1000b980;
stock_epilogue = 0x1000b9a8;
SECTIONS
{
  .hook 0x1000b97c : { KEEP(*(.hook)) }
  .payload 0x1001731c : {
    KEEP(*(.payload))
    KEEP(*(.payload.monitor))
    KEEP(*(.payload.bridge))
    KEEP(*(.text*))
    KEEP(*(.rodata*))
    KEEP(*(.payload.state))
  }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
  ASSERT(. <= 0x10018000, "slot bridge exceeds LPC1820 local SRAM")
}
