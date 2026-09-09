#include <assert.h>
#include <string.h>
#include "tt-read-prepare-policy.h"
#include "tt-read-policy-lifetime.h"
#include "tt-read-submit.h"
static void barrier(void) {}
int main(void) {
    const struct tt_read_lifecycle zero = {0};
    struct tt_read_lifecycle s = zero;
    struct tt_scalar_read_binding policy[1] = {{0x1234,3,1}};
    uint32_t count = 1;
    uint8_t frame[16], before[16];
    memset(frame, 0xa5, sizeof frame); memcpy(before,frame,16);
    for (unsigned phase = 0; phase <= TT_READ_DISCONNECTED; ++phase) {
        s = zero; s.phase = phase;
        struct tt_read_lifecycle saved = s;
        int ok = tt_read_prepare_policy(&s,frame,10,20,policy,1,0);
        int allowed = phase == TT_READ_IDLE || phase == TT_READ_COMPLETE || phase == TT_READ_EXPIRED;
        assert(ok == allowed);
        if (!allowed) assert(!memcmp(&s,&saved,sizeof s));
    }
    for (unsigned kind = 0; kind < 7; ++kind) {
        s = zero; memcpy(frame,before,16); policy[0].enabled_scalar = kind == 5 ? 0 : 1;
        if (kind == 6) s.high_water_id = 0xfffffffeu;
        struct tt_read_lifecycle saved = s;
        assert(!tt_read_prepare_policy(&s,frame,10,kind == 0 ? 0 : (kind == 1 ? 0x80000000u : 20),
            kind == 2 ? 0 : policy,kind == 3 ? 17 : 1,kind == 4 ? 1 : 0));
        assert(!memcmp(&s,&saved,sizeof s) && !memcmp(frame,before,16));
    }
    s = zero; policy[0].enabled_scalar = 1;
    assert(tt_read_prepare_policy(&s,frame,UINT32_MAX-5,20,policy,1,0));
    assert(s.request_id == 0x80000000u && s.high_water_id == s.request_id);
    const uint8_t expected[16] = {2,0,0,8,0,0,0,128,0x34,0x12,0,0,3,0,0,0};
    assert(!memcmp(frame,expected,16));
    /* Owner keeps this frame across retries; another preparation cannot
     * overwrite it while the first is pending, even for a different binding.
     */
    policy[0].object_handle = 0x9999;
    struct tt_read_lifecycle pending = s;
    assert(!tt_read_prepare_policy(&s,frame,0,20,policy,1,0));
    assert(!memcmp(&s,&pending,sizeof s) && !memcmp(frame,expected,16));
    struct tt_frame_admission busy_owner = {.stock_active=1};
    assert(tt_read_submit_prepared(&s,&busy_owner,0,1,0,0,frame,barrier)==TT_SUBMIT_BUSY);
    assert(!memcmp(&s,&pending,sizeof s) && !memcmp(frame,expected,16));
    uint32_t meta[8] = {0x10008a0c,512,0,0,0,0,0,0};
    uint8_t storage[512] = {0};
    busy_owner.stock_active = 0;
    assert(tt_read_submit_prepared(&s,&busy_owner,1,1,meta,storage,frame,barrier)==TT_SUBMIT_PUBLISHED);
    assert(!memcmp(storage,expected,16) && s.phase == TT_READ_INFLIGHT);
    assert(tt_read_submit_prepared(&s,&busy_owner,2,1,0,0,0,barrier)==TT_SUBMIT_REJECTED);
    tt_read_policy_revoke(&s,policy,&count);
    struct tt_frame_admission owner = {0};
    /* Revocation after preparation rejects before following ring/frame pointers. */
    assert(tt_read_submit_prepared(&s,&owner,0,1,0,0,0,barrier)==TT_SUBMIT_REJECTED);
    assert(s.high_water_id == 0x80000000u && count == 0);
    s = zero; s.high_water_id = 0xfffffffdu; policy[0].enabled_scalar = 1;
    assert(tt_read_prepare_policy(&s,frame,0,20,policy,1,0));
    assert(s.request_id == 0xfffffffeu);
    tt_read_poll(&s,20);
    struct tt_read_lifecycle saved = s;
    memcpy(before,frame,16);
    assert(!tt_read_prepare_policy(&s,frame,21,20,policy,1,0));
    assert(!memcmp(&s,&saved,sizeof s) && !memcmp(frame,before,16));
    return 0;
}
