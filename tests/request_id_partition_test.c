#include <assert.h>
#include "tt-request-id-partition.h"
#include "tt-scalar-reply.h"

static void put32(uint8_t *p, uint32_t x) {
    for (unsigned i = 0; i < 4; ++i) p[i] = (uint8_t)(x >> (8 * i));
}

int main(void) {
    const uint32_t boundaries[] = {0, 1, 2, 0x7ffffffe, 0x7fffffff,
                                  0x80000000, 0xfffffffd, 0xfffffffe, 0xffffffff};
    for (unsigned i = 0; i < sizeof(boundaries)/sizeof(boundaries[0]); ++i) {
        uint32_t counter = boundaries[i];
        uint32_t id = tt_stock_id_candidate(&counter);
        assert(id >= 1 && id <= 0x7fffffff);
        assert(counter >= 1 && counter <= 0x7fffffff);
        if (boundaries[i] >= 1 && boundaries[i] <= 0x7fffffff)
            assert(id == boundaries[i]);
        else assert(id == 1);
    }
    uint32_t counter = 0x7ffffffe;
    assert(tt_stock_id_candidate(&counter) == 0x7ffffffe);
    assert(tt_stock_id_candidate(&counter) == 0x7fffffff);
    assert(tt_stock_id_candidate(&counter) == 1);
    uint32_t high = 0, out = 0;
    for (unsigned i = 0; i < 65536; ++i) {
        assert(tt_diagnostic_id_burn(&high, &out));
        assert(out == 0x80000000u + i && high == out);
        assert(tt_stock_id_candidate(&counter) < out);
    }
    high = 0xfffffffd;
    assert(tt_diagnostic_id_burn(&high, &out) && out == 0xfffffffe);
    out = 123;
    assert(!tt_diagnostic_id_burn(&high, &out));
    assert(high == 0xfffffffe && out == 123);
    const uint32_t invalid[] = {1, 0x7fffffff, 0xffffffff};
    for (unsigned i = 0; i < 3; ++i) {
        high = invalid[i];
        assert(!tt_diagnostic_id_burn(&high, &out));
        assert(high == invalid[i] && out == 123);
    }
    /* Our original-wire and normalized parsers preserve proposed IDs.
       Synthetic frames do NOT establish DSP echo behavior. */
    const uint32_t ids[] = {1, 0x7fffffff, 0x80000000, 0x80000001, 0xfffffffe};
    for (unsigned i = 0; i < 5; ++i) {
        uint8_t wire[12] = {0}, record[16] = {0};
        struct tt_scalar_reply parsed;
        put32(wire, ids[i]); put32(wire + 4, 1); put32(wire + 8, 0x12345678);
        assert(tt_scalar_reply_parse(wire, sizeof wire, &parsed));
        assert(parsed.id == ids[i] && parsed.value == 0x12345678);
        put32(record, ids[i]); put32(record + 4, 4);
        put32(record + 8, 0x10001000); put32(record + 12, 4);
        assert(tt_scalar_reply_normalized(record, sizeof record, 0x10001000,
                                         wire + 8, 4, &parsed));
        assert(parsed.id == ids[i]);
        put32(wire + 4, 0xffffffff);
        assert(tt_scalar_reply_parse(wire, 8, &parsed));
        assert(parsed.id == ids[i] && parsed.error == -1);
    }
    return 0;
}
