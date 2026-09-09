ENTRY(tt_stock_owner_gate)
tt_probe_submissions = 0x20003cac;
tt_metadata_takeover_state = 0x2000d48c;
tt_stock_ep0_writers = 0x2000d4cc;
SECTIONS {
    .receive_gate_patch 0x10011f5a : { *(.receive_gate_patch) }
    .transmit_gate_patch 0x10011fda : { *(.transmit_gate_patch) }
    .receive_return_patch 0x10011fa8 : { *(.receive_return_patch) }
    .transmit_return_patch 0x1001201e : { *(.transmit_return_patch) }
    .stock_owner_veneer 0x10017ff8 : { *(.stock_owner_veneer) }
    .stock_owner_gate 0x1402f200 : { *(.stock_owner_gate) }
    ASSERT(SIZEOF(.receive_gate_patch)==4,"receive patch width")
    ASSERT(SIZEOF(.transmit_gate_patch)==4,"transmit patch width")
    ASSERT(SIZEOF(.stock_owner_veneer)==8,"near veneer width")
    ASSERT(ADDR(.stock_owner_gate)+SIZEOF(.stock_owner_gate)<=0x1402f300,"gate overflow")
    /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
