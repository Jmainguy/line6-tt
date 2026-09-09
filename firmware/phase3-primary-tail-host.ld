ENTRY(phase3_hook)
stock_request_1_resume = 0x1000b980;
stock_epilogue = 0x1000b9a8;
SECTIONS
{
  .hook 0x1000b97c : { KEEP(*(.hook)) }
  /* 0x10016b1c..0x1001731b is the stock process stack plus guard.
   * The reset vector sets the initial stack ceiling to 0x1001731c and all
   * ARM stacks grow downward, so executable data begins above that ceiling. */
  .payload 0x1001731c : {
    KEEP(*(.payload))
    KEEP(*(.payload.monitor))
    KEEP(*(.text*))
    . = 0x10017570;
  }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
  ASSERT(. <= 0x10018000, "monitor payload exceeds LPC1820 96-KiB local SRAM")
  ASSERT(SIZEOF(.payload) == 596, "monitor payload must retain its audited 596-byte extent")
}
