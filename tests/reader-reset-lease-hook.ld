/* Isolated hook execution; policy and epoch callbacks are observation spies. */
ENTRY(tt_probe_usb_reset_intercept)
tt_metadata_takeover_state = 0x2000d48c;
tt_probe_setup_observe_aligned = 0x10001041;
tt_probe_policy_revoke_aligned = 0x10001061;
tt_stock_usb_reset = 0x10011915;
SECTIONS {
 .patch 0x100125b6 : { *(.usb_reset_patch) }
 .hook 0x1001731c : { *(.text* .rodata*) *(.reset_intercept) }
 ASSERT(SIZEOF(.hook)<=0x100,"isolated reset hook overflow")
 /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
