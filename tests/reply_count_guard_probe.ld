tt_reply_count_resume = 0x1008269c;
SECTIONS {
  .patch 0x10082698 : { *(.patch) }
  .guard 0x10089a00 : { *(.guard) }
  /DISCARD/ : { *(.ARM.attributes) *(.comment) }
}
ASSERT(SIZEOF(.patch) == 4, "must replace shift/store only")
ASSERT(SIZEOF(.guard) <= 64, "bounded guard")
