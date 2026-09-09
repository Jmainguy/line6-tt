#include <assert.h>
#include <string.h>
#include "tt-owned-reply.h"

static void put(uint8_t *p, uint32_t x) {
    for (unsigned i = 0; i < 4; ++i) p[i] = (uint8_t)(x >> (8*i));
}
int main(void) {
    uint8_t record[16] = {0}, payload[4] = {0x78,0x56,0x34,0x12};
    put(record + 4, 4); put(record + 8, 0x1000); put(record + 12, 4);
    struct tt_read_lifecycle s = {0};
    assert(tt_read_prepare(&s, 0x80000000, 100, 10));
    assert(tt_read_admitted(&s, 101, 16));
    struct tt_read_lifecycle before = s;
    const uint32_t stock[] = {0,1,0x7fffffff,0xffffffff};
    for (unsigned i = 0; i < 4; ++i) {
        put(record, stock[i]);
        assert(tt_owned_reply_route(&s, 102, record, 16, 0, 0, 0) == TT_REPLY_STOCK);
        assert(memcmp(&s, &before, sizeof s) == 0);
    }
    put(record, 0x80000000);
    for (unsigned n = 0; n < 20; ++n) if (n != 16) {
        assert(tt_owned_reply_route(&s, 102, record, n, 0x1000, payload, 4)
               == TT_REPLY_INVALID_RECORD);
        assert(memcmp(&s, &before, sizeof s) == 0);
    }
    put(record + 4, 1); /* normalized bytes, not wire word count */
    assert(tt_owned_reply_route(&s, 102, record, 16, 0x1000, payload, 4)
           == TT_REPLY_OWNED_MALFORMED);
    assert(memcmp(&s, &before, sizeof s) == 0);
    put(record + 4, 4); put(record, 0x80000001);
    assert(tt_owned_reply_route(&s, 102, record, 16, 0x1000, payload, 4)
           == TT_REPLY_OWNED_IGNORED);
    assert(memcmp(&s, &before, sizeof s) == 0);
    put(record, 0x80000000);
    assert(tt_owned_reply_route(&s, 102, record, 16, 0x1000, payload, 4)
           == TT_REPLY_OWNED_COMPLETED);
    assert(s.value_bits == 0x12345678 && s.phase == TT_READ_COMPLETE);
    before = s;
    assert(tt_owned_reply_route(&s, 103, record, 16, 0x1000, payload, 4)
           == TT_REPLY_OWNED_IGNORED);
    assert(memcmp(&s, &before, sizeof s) == 0);
    assert(tt_read_prepare(&s, 0x80000001, 200, 10));
    assert(tt_read_admitted(&s, 201, 16)); put(record, 0x80000001);
    assert(tt_owned_reply_route(&s, 210, record, 16, 0x1000, payload, 4)
           == TT_REPLY_OWNED_IGNORED);
    assert(s.phase == TT_READ_EXPIRED && s.value_bits == 0);
    tt_read_disconnect(&s); before = s;
    assert(tt_owned_reply_route(&s, 211, record, 16, 0x1000, payload, 4)
           == TT_REPLY_OWNED_IGNORED);
    assert(memcmp(&s, &before, sizeof s) == 0);
    s = (struct tt_read_lifecycle){0};
    assert(tt_read_prepare(&s, 0x80000002, 300, 10));
    assert(tt_read_admitted(&s, 301, 16)); put(record, 0x80000002);
    put(record + 4, 0xfffffffc); put(record + 8, 0xffffffff);
    assert(tt_owned_reply_route(&s, 302, record, 16, 0, 0, 0)
           == TT_REPLY_OWNED_COMPLETED);
    assert(s.error == -4 && s.value_bits == 0);
    /* Exhaustive phase classification: only INFLIGHT can accept a match.
       Every other owned result must remain excluded from stock dispatch. */
    put(record + 4, 4); put(record + 8, 0x1000);
    for (uint32_t phase = TT_READ_IDLE; phase <= TT_READ_DISCONNECTED; ++phase) {
        s = (struct tt_read_lifecycle){phase, 0x80000002, 0x80000002,
                                      300, 10, -7, 99};
        before = s;
        enum tt_reply_route result = tt_owned_reply_route(
            &s, 302, record, 16, 0x1000, payload, 4);
        assert(result == (phase == TT_READ_INFLIGHT ? TT_REPLY_OWNED_COMPLETED
                                                   : TT_REPLY_OWNED_IGNORED));
        if (phase != TT_READ_INFLIGHT) assert(memcmp(&s, &before, sizeof s) == 0);
    }
    return 0;
}
