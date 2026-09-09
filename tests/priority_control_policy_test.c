#include <assert.h>
#include <string.h>
#include "tt-priority-control-policy.h"

int main(void) {
    struct tt_scalar_read_binding policy[TT_CONTROL_COUNT];
    struct tt_scalar_read_binding before[TT_CONTROL_COUNT];
    memset(policy, 0xa5, sizeof policy);
    memcpy(before, policy, sizeof policy);
    uint32_t count = 0xa5a5a5a5u;
    assert(!tt_priority_control_policy_build(policy, &count, 0));
    assert(count == 0xa5a5a5a5u && !memcmp(policy, before, sizeof policy));
    assert(!tt_priority_control_policy_build(0, &count, 1));
    assert(!tt_priority_control_policy_build(policy, 0, 1));

    assert(tt_priority_control_policy_build(policy, &count, 0x12345678u));
    assert(count == TT_CONTROL_COUNT);
    const uint32_t ids[TT_CONTROL_COUNT] = {2, 5, 6, 7, 3};
    for (uint32_t i = 0; i < count; ++i) {
        assert(policy[i].object_handle == 0x12345678u);
        assert(policy[i].wire_property_id == ids[i]);
        assert(policy[i].enabled_scalar == 1);
        uint8_t frame[16] = {0};
        assert(tt_property_read_frame(frame, 0x80000000u + i,
                                      policy, count, i));
        assert(frame[0] == 2 && frame[3] == 8);
        assert(frame[8] == 0x78 && frame[9] == 0x56 &&
               frame[10] == 0x34 && frame[11] == 0x12);
        assert(frame[12] == ids[i]);
    }
    uint8_t untouched[16], frame[16];
    memset(frame, 0x5a, sizeof frame); memcpy(untouched, frame, sizeof frame);
    assert(!tt_property_read_frame(frame, 0x80000000u, policy, count, count));
    assert(!memcmp(frame, untouched, sizeof frame));

    struct tt_reader_session session = {0};
    struct tt_read_lifecycle read = {0};
    struct tt_host_read_transaction journal = {0};
    struct tt_runtime_property_descriptor descriptors[8] = {
        {0x25d,3,{0},1,0,0x3f800000},
        {0x399,1,{0},2,0,0},
        {0x25f,2,{0},3,0,1},
        {0x260,3,{0},4,0,0x3f800000},
        {0x39a,1,{0},5,0,0},
        {0x39b,1,{0},6,0,0},
        {0x261,1,{0},7,0,0},
        {0x262,3,{0},8,0,0x3f800000},
    };
    memset(policy, 0, sizeof policy); count = 0;
    assert(tt_priority_control_policy_activate_initial(policy, &count,
        &session, &read, &journal, 0x10004368, 0x10004368, 0, UINT32_MAX,
        0x00314000, 0x10006940, descriptors, 8));
    assert(count == TT_CONTROL_COUNT && policy[0].object_handle == 0x00314000);

    /* Every identity/lifecycle class fails closed without partial publish. */
    for (uint32_t fault = 0; fault < 14; ++fault) {
        struct tt_reader_session s = {0};
        struct tt_read_lifecycle r = {0};
        struct tt_host_read_transaction j = {0};
        struct tt_runtime_property_descriptor d[8]; memcpy(d,descriptors,sizeof d);
        uint32_t rp=0x10004368, sp=rp, parent=0, marker=UINT32_MAX;
        uint32_t peer=0x00314000, dp=0x10006940, n=8; count=0;
        memset(policy,0xa5,sizeof policy); memcpy(before,policy,sizeof policy);
        switch (fault) {
        case 0: s.phase=TT_SESSION_BOUND; break;
        case 1: r.phase=TT_READ_COMPLETE; break;
        case 2: r.high_water_id=0x80000000u; break;
        case 3: j.token=1; break;
        case 4: count=1; break;
        case 5: rp=0; break;
        case 6: sp+=0x20; break;
        case 7: parent=1; break;
        case 8: marker=0; break;
        case 9: peer=0; break;
        case 10: dp+=20; break;
        case 11: n=7; break;
        case 12: d[1].catalog_key^=1; break;
        default: d[2].tag^=1; break;
        }
        uint32_t saved_count=count;
        assert(!tt_priority_control_policy_activate_initial(policy,&count,
            &s,&r,&j,rp,sp,parent,marker,peer,dp,d,n));
        assert(count==saved_count && !memcmp(policy,before,sizeof policy));
    }
    return 0;
}
