/* RETIRED: disproved contiguous image mapping. Never install this artifact.
 * The current element-aware linker is phase3-primary-tail-host.ld. */
ENTRY(phase3_hook)
SECTIONS
{
  .hook 0x10002a7c : { KEEP(*(.hook)) }
  .veneer 0x10000250 : { KEEP(*(.veneer)) }
  .payload 0x1402d004 : { KEEP(*(.payload)) KEEP(*(.payload.monitor)) }
  ASSERT(. <= 0x14030000, "monitor payload exceeds MainCode bank")
}
