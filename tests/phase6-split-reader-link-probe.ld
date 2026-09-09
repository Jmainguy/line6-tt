/* Offline multi-bank fit probe, never installation authorization. */
ENTRY(phase3_hook)
stock_request_1_resume = 0x1000b980;
stock_epilogue = 0x1000b9a8;
tt_stock_fixed_resume = 0x100824d0;
tt_stock_streamed_resume = 0x100824fe;
tt_stock_notification_resume = 0x1008257e;
tt_stock_id_step_resume = 0x10082292;
tt_stock_reply_resume = 0x10082fec;
tt_stock_reply_done = 0x1008301c;
tt_stock_close_resume = 0x100829da;
tt_stock_model_resume = 0x10082bd8;
tt_stock_reader_kick = 0x1000a1e9;
SECTIONS {
    .hook 0x1000b97c : { KEEP(*(.hook)) }
    .payload 0x1001731c : {
        KEEP(*(.payload))
        KEEP(*(.payload.monitor))
        KEEP(*(.payload.bridge))
        KEEP(*(EXCLUDE_FILE (*lifecycle.o *reply.o *reply_hook.o *reader_close_hook.o *reader_model_hook.o *frame_hook_*.o *frame_helpers.o *frame_ring.o *read_policy.o *request_id_hook.o) .text* .rodata*))
    }
    .id_patch 0x10082288 : { KEEP(*(.id_patch)) }
    .fixed_patch 0x100824cc : { KEEP(*(.fixed_patch)) }
    .streamed_patch 0x100824fa : { KEEP(*(.streamed_patch)) }
    .notification_patch 0x1008257a : { KEEP(*(.notification_patch)) }
    .reply_patch 0x10082fe8 : { KEEP(*(.reply_patch)) }
    .close_patch 0x100829d6 : { KEEP(*(.close_patch)) }
    .model_patch 0x10082bd4 : { KEEP(*(.model_patch)) }
    .reader_code 0x10089930 : {
        KEEP(*lifecycle.o(.text* .rodata*))
        KEEP(*reply.o(.text* .rodata*))
        KEEP(*frame_hook_*.o(.text* .rodata*))
        KEEP(*frame_helpers.o(.text* .rodata*))
        KEEP(*frame_ring.o(.text* .rodata*))
        KEEP(*read_policy.o(.text* .rodata*))
        KEEP(*request_id_hook.o(.text* .rodata*))
        KEEP(*reply_hook.o(.text* .rodata*))
        KEEP(*reader_close_hook.o(.text* .rodata*))
        KEEP(*reader_model_hook.o(.text* .rodata*))
    }
    .ahb_state 0x200020a4 : {
        KEEP(*(.payload.state))
        . = ALIGN(4);
        KEEP(*(.bss*))
        KEEP(*(.frame_state))
        KEEP(*(.policy_state))
        KEEP(*(.prepared_frame))
        KEEP(*(.host_transaction))
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(ADDR(.payload) + SIZEOF(.payload) <= 0x10018000, "near code overflow")
    ASSERT(ADDR(.reader_code) + SIZEOF(.reader_code) <= 0x1008a000, "reader bank overflow")
    ASSERT(ADDR(.ahb_state) + SIZEOF(.ahb_state) <= 0x20004000, "AHB state overflow")
}
