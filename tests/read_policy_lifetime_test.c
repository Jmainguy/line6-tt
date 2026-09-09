#include <assert.h>
#include <string.h>
#include "tt-read-policy-lifetime.h"
#include "tt-read-submit.h"

int main(void) {
    for (unsigned phase = TT_READ_IDLE; phase <= TT_READ_DISCONNECTED; ++phase)
    for (unsigned n = 0; n <= 16; ++n) {
        struct tt_read_lifecycle read = {phase, 0x80000042u, 0x80000042u,
                                         100, 20, -1, 42};
        struct tt_scalar_read_binding policy[17];
        for (unsigned i = 0; i < 17; ++i)
            policy[i] = (struct tt_scalar_read_binding){0x1234,15,1};
        struct tt_scalar_read_binding sentinel = policy[n];
        uint32_t count = n;
        uint8_t frame[16], before[16];
        memset(frame,0xa5,16); memcpy(before,frame,16);
        tt_read_policy_revoke(&read,policy,&count);
        assert(count == 0);
        assert(read.phase == (phase == TT_READ_SEND_FAILED ?
                             TT_READ_SEND_FAILED : TT_READ_DISCONNECTED));
        assert(read.high_water_id == 0x80000042u && read.request_id == 0x80000042u);
        assert(read.error == 0 && read.value_bits == 0);
        for (unsigned i = 0; i < n; ++i)
            assert(!policy[i].object_handle && !policy[i].wire_property_id &&
                   !policy[i].enabled_scalar);
        assert(!memcmp(&policy[n],&sentinel,sizeof sentinel));
        assert(!tt_property_read_frame(frame,0x80000043u,policy,count,0));
        assert(!memcmp(frame,before,16));
        assert(!tt_read_prepare(&read,0x80000043u,101,20));
        assert(!tt_read_reply(&read,101,0x80000042u,0,99));
        struct tt_frame_admission owner = {0};
        /* An already encoded stale frame cannot reach ring access after revoke. */
        assert(tt_read_submit_prepared(&read,&owner,101,1,0,0,0,0)==TT_SUBMIT_REJECTED);
        tt_read_policy_revoke(&read,policy,&count);
        assert(count == 0 && !memcmp(&policy[n],&sentinel,sizeof sentinel));
    }
    struct tt_read_lifecycle read = {0};
    uint32_t count = UINT32_MAX;
    tt_read_policy_revoke(&read,0,&count);
    assert(!count && read.phase == TT_READ_DISCONNECTED);
    return 0;
}
