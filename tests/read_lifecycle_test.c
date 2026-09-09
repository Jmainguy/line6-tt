#include <assert.h>
#include <stdint.h>
#include "tt-read-lifecycle.h"
#include "tt-scalar-reply.h"

int main(void) {
    for (uint32_t phase = TT_READ_IDLE; phase <= TT_READ_DISCONNECTED; ++phase) {
        struct tt_read_lifecycle closed = {phase, 42, 42, 0, 10, -7, 0xdeadbeef};
        tt_read_disconnect(&closed);
        uint32_t expected = phase == TT_READ_SEND_FAILED ? TT_READ_SEND_FAILED : TT_READ_DISCONNECTED;
        assert(closed.phase == expected);
        assert(closed.high_water_id == 42 && closed.request_id == 42);
        assert(!closed.error && !closed.value_bits);
        for (uint32_t bytes = 0; bytes <= 32; ++bytes)
            assert(!tt_read_admitted(&closed, 1, bytes));
        assert(!tt_read_reply(&closed, 1, 42, 0, 123));
        assert(!tt_read_reply(&closed, 1, 42, -4, 123));
        assert(!tt_read_prepare(&closed, 43, 1, 10));
        tt_read_poll(&closed, UINT32_MAX);
        tt_read_disconnect(&closed);
        assert(closed.phase == expected && closed.high_water_id == 42);
        assert(!closed.error && !closed.value_bits);
    }
    uint8_t normalized[16] = {42, 0, 0, 0, 4, 0, 0, 0,
                             0, 0x10, 0, 0, 4, 0, 0, 0};
    uint8_t payload[4] = {0xef, 0xbe, 0xad, 0xde};
    struct tt_scalar_reply decoded = {0};
    assert(tt_scalar_reply_normalized(normalized, 16, 0x1000, payload, 4, &decoded));
    assert(decoded.value == 0xdeadbeefu && decoded.id == 42);
    for (size_t length = 0; length <= 32; ++length) {
        struct tt_scalar_reply unchanged = {7, -7, 7};
        if (length != 16) {
            assert(!tt_scalar_reply_normalized(normalized, length, 0x1000, payload, 4, &unchanged));
            assert(unchanged.id == 7 && unchanged.error == -7 && unchanged.value == 7);
        }
    }
    assert(!tt_scalar_reply_normalized(normalized, 16, 0x1000, payload, 513, &decoded));
    uint8_t wrapping[16] = {42, 0, 0, 0, 4, 0, 0, 0,
                            0xff, 0xff, 0xff, 0xff, 4, 0, 0, 0};
    assert(!tt_scalar_reply_normalized(wrapping, 16, UINT32_MAX, payload, 4, &decoded));
    normalized[4] = 1; /* wire word count is NOT normalized byte length */
    assert(!tt_scalar_reply_normalized(normalized, 16, 0x1000, payload, 4, &decoded));
    normalized[4] = 4;
    normalized[8] = 1; /* one-byte buffer overrun */
    assert(!tt_scalar_reply_normalized(normalized, 16, 0x1000, payload, 4, &decoded));
    normalized[8] = 0;
    for (size_t size = 0; size < 4; ++size)
        assert(!tt_scalar_reply_normalized(normalized, 16, 0x1000, payload, size, &decoded));
    assert(!tt_scalar_reply_normalized(normalized, 15, 0x1000, payload, 4, &decoded));
    assert(!tt_scalar_reply_normalized(normalized, 16, 0x1001, payload, 4, &decoded));
    normalized[12] = 3;
    assert(!tt_scalar_reply_normalized(normalized, 16, 0x1000, payload, 4, &decoded));
    normalized[12] = 5;
    assert(!tt_scalar_reply_normalized(normalized, 16, 0x1000, payload, 4, &decoded));
    normalized[4] = 0xff; normalized[5] = normalized[6] = normalized[7] = 0xff;
    assert(tt_scalar_reply_normalized(normalized, 16, 0, 0, 0, &decoded));
    assert(decoded.error == -1 && decoded.value == 0);
    uint8_t wire[13] = {42, 0, 0, 0, 1, 0, 0, 0, 0xef, 0xbe, 0xad, 0xde, 0};
    struct tt_scalar_reply parsed = {7, -7, 7};
    for (size_t length = 0; length <= 13; ++length) {
        parsed = (struct tt_scalar_reply){7, -7, 7};
        assert(tt_scalar_reply_parse(wire, length, &parsed) == (length == 12));
        if (length != 12) assert(parsed.id == 7 && parsed.error == -7 && parsed.value == 7);
    }
    assert(tt_scalar_reply_parse(wire, 12, &parsed));
    assert(parsed.id == 42 && parsed.value == 0xdeadbeefu && !parsed.error);
    wire[4] = 2;
    assert(!tt_scalar_reply_parse(wire, 12, &parsed));
    wire[4] = 0xfc; wire[5] = wire[6] = wire[7] = 0xff;
    assert(tt_scalar_reply_parse(wire, 8, &parsed));
    assert(parsed.error == -4 && parsed.value == 0);
    assert(!tt_scalar_reply_parse(wire, 12, &parsed));
    wire[4] = wire[5] = wire[6] = 0; wire[7] = 0x80;
    assert(tt_scalar_reply_parse(wire, 8, &parsed) && parsed.error == INT32_MIN);
    wire[0] = 0;
    assert(!tt_scalar_reply_parse(wire, 8, &parsed));
    wire[0] = wire[1] = wire[2] = wire[3] = 0xff;
    assert(!tt_scalar_reply_parse(wire, 8, &parsed));
    assert(!tt_scalar_reply_parse(0, 8, &parsed));
    assert(!tt_scalar_reply_parse(wire, 8, 0));
    struct tt_read_lifecycle s = {0};
    assert(!tt_read_prepare(&s, 0, 0, 10));
    assert(!tt_read_prepare(&s, UINT32_MAX, 0, 10));
    assert(!tt_read_prepare(&s, 1, 0, 0));
    assert(!tt_read_prepare(&s, 1, 0, 0x80000000u));
    assert(tt_read_prepare(&s, 1, 100, 10));
    assert(!tt_read_reply(&s, 100, 1, 0, 99));
    assert(!tt_read_prepare(&s, 2, 100, 10));
    assert(tt_read_admitted(&s, 101, 16));
    assert(!tt_read_reply(&s, 102, 2, 0, 99));
    assert(!tt_read_reply(&s, 102, 1, 1, 99));
    assert(tt_read_reply(&s, 109, 1, 0, 0x7fc00000u));
    assert(!tt_read_reply(&s, 109, 1, 0, 123));
    assert(s.value_bits == 0x7fc00000u);
    assert(!tt_read_prepare(&s, 1, 200, 10));
    assert(tt_read_prepare(&s, 2, UINT32_MAX - 4, 10));
    assert(tt_read_admitted(&s, UINT32_MAX - 3, 16));
    assert(!tt_read_reply(&s, 5, 2, 0, 123)); /* exact wrapped deadline */
    assert(s.phase == TT_READ_EXPIRED && s.value_bits == 0);
    assert(tt_read_prepare(&s, 3, 20, 10));
    assert(tt_read_admitted(&s, 20, 16));
    assert(!tt_read_reply(&s, 21, 2, 0, 123)); /* old epoch-local ID */
    assert(tt_read_reply(&s, 21, 3, -4, 123));
    assert(s.error == -4 && s.value_bits == 0);
    struct tt_read_lifecycle sized = {0};
    assert(tt_read_prepare(&sized, 1, 100, 10));
    assert(tt_read_admitted_sized(&sized, 101, 12, 12));
    assert(sized.phase == TT_READ_INFLIGHT);
    assert(tt_read_reply(&sized, 102, 1, 0, 48000));
    assert(sized.value_bits == 48000);
    struct tt_read_lifecycle wrong_sized = {0};
    assert(tt_read_prepare(&wrong_sized, 1, 100, 10));
    assert(!tt_read_admitted_sized(&wrong_sized, 101, 16, 12));
    assert(wrong_sized.phase == TT_READ_SEND_FAILED);
    struct tt_read_lifecycle zero_sized = {0};
    assert(tt_read_prepare(&zero_sized, 1, 100, 10));
    assert(!tt_read_admitted_sized(&zero_sized, 101, 0, 0));
    assert(zero_sized.phase == TT_READ_SEND_FAILED);
    for (uint32_t accepted = 0; accepted <= 32; ++accepted) {
        struct tt_read_lifecycle isolated = {0};
        assert(tt_read_prepare(&isolated, 4 + accepted, 100, 10));
        assert(tt_read_admitted(&isolated, 100, accepted) == (accepted == 16));
        tt_read_poll(&isolated, 110);
        assert(!tt_read_reply(&isolated, 111, 4 + accepted, 0, 123));
        if (accepted != 16)
            assert(!tt_read_prepare(&isolated, 99, 120, 10));
    }
    assert(tt_read_prepare(&s, UINT32_MAX - 1, 0, 10));
    assert(!tt_read_admitted(&s, 10, 16));
    assert(!tt_read_prepare(&s, 1, 20, 10)); /* never wrap IDs */
    struct tt_read_lifecycle partial_at_deadline = {0};
    assert(tt_read_prepare(&partial_at_deadline, 1, 0, 10));
    assert(!tt_read_admitted(&partial_at_deadline, 10, 8));
    assert(partial_at_deadline.phase == TT_READ_SEND_FAILED);
    assert(!tt_read_prepare(&partial_at_deadline, 2, 20, 10));
    return 0;
}
