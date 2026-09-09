/* RETIRED: this payload range is not loaded by image 0's descriptor chain.
 * The current element-aware linker is phase3-primary-tail-host.ld. */
ENTRY(phase3_hook)
SECTIONS
{
  .hook 0x10002a7c : { KEEP(*(.hook)) }
  .payload 0x1008f59c : { KEEP(*(.payload)) KEEP(*(.payload.monitor)) }
  ASSERT(. <= 0x1009217c, "monitor payload exceeds common image-2/image-3 zero tail")
}
