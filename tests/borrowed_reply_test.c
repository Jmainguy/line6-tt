#include <assert.h>
#include <string.h>
#include "tt-borrowed-reply.h"
static void word(uint8_t *p, uint32_t v) {
    for (unsigned i=0;i<4;++i) p[i]=(uint8_t)(v>>(i*8));
}
int main(void) {
    uint8_t record[16]={0}, payload[4]={0x78,0x56,0x34,0x12};
    struct tt_read_lifecycle s={0};
    assert(tt_read_prepare(&s,0x80000001,100,10));
    assert(tt_read_admitted(&s,100,16));
    struct tt_read_lifecycle old=s;
    assert(tt_borrowed_reply_route(&s,101,0,0,0,0,0)==TT_REPLY_STOCK);
    assert(!memcmp(&old,&s,sizeof s));
    word(record,42);
    assert(tt_borrowed_reply_route(&s,101,0x10003f60,record,0,0,0)==TT_REPLY_STOCK);
    word(record,0x80000002);
    assert(tt_borrowed_reply_route(&s,101,0x10003f60,record,0,0,0)==TT_REPLY_OWNED_IGNORED);
    word(record,0x80000001);word(record+4,4);word(record+8,0x10004000);word(record+12,512);
    for (unsigned bad=0;bad<4;++bad) {
        uint8_t changed[16];memcpy(changed,record,16);
        if (bad==0) word(changed+4,1); // wire count is not normalized bytes
        if (bad==1) word(changed+8,0x10004004);
        if (bad==2) word(changed+12,4);
        uint32_t cap=bad==3?4:512;
        assert(tt_borrowed_reply_route(&s,101,0x10003f60,changed,0x10004000,payload,cap)==TT_REPLY_OWNED_MALFORMED);
        assert(!memcmp(&old,&s,sizeof s));
    }
    // Only four payload bytes are accessible here despite a 512-byte stock
    // capacity: the host fixture catches any attempt to bulk-copy the payload
    // when run with an address sanitizer, and the algorithm has a fixed loop.
    assert(tt_borrowed_reply_route(&s,101,0x10003f60,record,0x10004000,payload,512)==TT_REPLY_OWNED_COMPLETED);
    assert(s.value_bits==0x12345678);
    memset(payload,0,4);assert(s.value_bits==0x12345678); // no retained pointer
    s=old;
    word(record+4,0x80000000);word(record+8,UINT32_MAX);word(record+12,UINT32_MAX);
    assert(tt_borrowed_reply_route(&s,101,0x10003f60,record,0,0,0)==TT_REPLY_OWNED_COMPLETED);
    assert(s.error==INT32_MIN && s.value_bits==0);
    s=old;
    assert(tt_borrowed_reply_route(&s,110,0x10003f60,record,0,0,0)==TT_REPLY_OWNED_IGNORED);
    assert(s.phase==TT_READ_EXPIRED);
    return 0;
}
