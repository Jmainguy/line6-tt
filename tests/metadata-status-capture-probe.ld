/* Provisional flash/SRAM gap fit only; not an installed allocation. */
ENTRY(tt_metadata_status_capture_probe)
tt_probe_submissions = 0x20003cac;
tt_metadata_original_status = 0x2000d480;
tt_status_attribution_provider = 0x10001061; /* harness stub, NOT installed */
tt_status_stock_resume = 0x10012105;
SECTIONS {
    .status_patch 0x10012100 : { *(.status_patch) }
    .status_veneer 0x10017ff0 : { *(.status_veneer) }
    ASSERT(SIZEOF(.status_patch)==0 || SIZEOF(.status_patch)==4,"stock patch width")
    ASSERT(SIZEOF(.status_veneer)==0 || SIZEOF(.status_veneer)==8,"near veneer width")
    .text 0x1402f000 : { *(.text* .rodata*) }
    ASSERT(ADDR(.text)+SIZEOF(.text)<=0x1402f100,"capture overlaps route")
    .status_route 0x1402f100 : { *(.status_route) }
    ASSERT(ADDR(.status_route)+SIZEOF(.status_route)<=0x14030000,"route exceeds candidate end")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
