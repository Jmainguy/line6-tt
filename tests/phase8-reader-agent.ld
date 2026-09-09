ENTRY(tt_phase8_reader_agent)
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
  .agent 0x20002400 : {
    LONG(0x31544741); LONG(1);
    LONG(__agent_load_end - ADDR(.agent)); LONG(32); LONG(7);
    LONG(0); LONG(0); LONG(0);
    KEEP(*(.agent.entry))
    *phase8-reader-agent.o(.text* .rodata*)
    *tt-transient-patch.o(.text* .rodata*)
    *read_snapshot.o(.text* .rodata*)
    *read_kick.o(.text* .rodata*)
  }
  .fixed_patch 0x100824cc : AT(ALIGN(LOADADDR(.agent)+SIZEOF(.agent),4)) {
    KEEP(*(.fixed_patch))
  }
  __fixed_patch_load = LOADADDR(.fixed_patch);
  .streamed_patch 0x100824fa : AT(LOADADDR(.fixed_patch)+SIZEOF(.fixed_patch)) {
    KEEP(*(.streamed_patch))
  }
  __streamed_patch_load = LOADADDR(.streamed_patch);
  .notification_patch 0x1008257a : AT(LOADADDR(.streamed_patch)+SIZEOF(.streamed_patch)) {
    KEEP(*(.notification_patch))
  }
  __notification_patch_load = LOADADDR(.notification_patch);
  .id_patch 0x10082288 : AT(LOADADDR(.notification_patch)+SIZEOF(.notification_patch)) {
    KEEP(*(.id_patch))
  }
  __id_patch_load = LOADADDR(.id_patch);
  .reply_patch 0x10082fe8 : AT(LOADADDR(.id_patch)+SIZEOF(.id_patch)) {
    KEEP(*(.reply_patch))
  }
  __reply_patch_load = LOADADDR(.reply_patch);
  .close_patch 0x100829d6 : AT(LOADADDR(.reply_patch)+SIZEOF(.reply_patch)) {
    KEEP(*(.close_patch))
  }
  __close_patch_load = LOADADDR(.close_patch);
  .model_patch 0x10082bd4 : AT(LOADADDR(.close_patch)+SIZEOF(.close_patch)) {
    KEEP(*(.model_patch))
  }
  __model_patch_load = LOADADDR(.model_patch);
  .reader_code 0x10089930 : AT(ALIGN(LOADADDR(.model_patch)+SIZEOF(.model_patch),4)) {
    __reader_exec_start = .;
    KEEP(*lifecycle.o(.text* .rodata*))
    KEEP(*reply.o(.text* .rodata*))
    KEEP(*frame_hook_*.o(.text* .rodata*))
    KEEP(*frame_helpers.o(.text* .rodata*))
    KEEP(*read_policy.o(.text* .rodata*))
    KEEP(*request_id_hook.o(.text* .rodata*))
    KEEP(*reply_hook.o(.text* .rodata*))
    KEEP(*reader_close_hook.o(.text* .rodata*))
    KEEP(*reader_model_hook.o(.text* .rodata*))
    __reader_exec_end = .;
  }
  __reader_load_start = LOADADDR(.reader_code);
  __reader_load_end = LOADADDR(.reader_code)+SIZEOF(.reader_code);
  __agent_load_end = __reader_load_end;
  .reader_state 0x20003700 (NOLOAD) : {
    __reader_state_start = .;
    KEEP(*(.agent.runtime))
    . = ALIGN(4);
    __reader_protocol_state_start = .;
    *(.bss*) *(.frame_state) *(.policy_state) *(.prepared_frame) *(.host_transaction)
    __reader_protocol_state_end = .;
    __reader_state_end = .;
  }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) }
  ASSERT(tt_phase8_reader_agent == 0x20002421,"agent entry mismatch")
  ASSERT(SIZEOF(.reader_code) <= 0x6d0,"reader exceeds audited near gap")
  ASSERT(SIZEOF(.fixed_patch)==4 && SIZEOF(.streamed_patch)==4 &&
         SIZEOF(.notification_patch)==4 && SIZEOF(.id_patch)==10,
         "patch template size mismatch")
  ASSERT(SIZEOF(.reply_patch)==4 && SIZEOF(.close_patch)==4 &&
         SIZEOF(.model_patch)==4,"lifecycle patch template size mismatch")
  ASSERT(__reader_state_end <= 0x20004000,"reader state exceeds AHB window")
  ASSERT(__agent_load_end <= 0x20003700,"agent load overlaps reader state")
}
