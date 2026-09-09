ENTRY(phase2_hook)
SECTIONS
{
  .hook 0x10002a7c : { KEEP(*(.hook)) }
  .veneer 0x10000250 : { KEEP(*(.veneer)) }
  .payload 0x1402d004 : { KEEP(*(.payload)) }
}
