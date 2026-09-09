#include <assert.h>
#include <string.h>
#include "tt-read-host-transaction.h"
#include "tt-read-policy-lifetime.h"
int main(void) {
    struct tt_host_read_transaction j={0};
    struct tt_read_lifecycle s={0};
    struct tt_scalar_read_binding policy[1]={{0x1234,3,1}};
    uint32_t count=1,id=0x55;
    uint8_t frame[16],before[16]; memset(frame,0xa5,16);
    assert(!tt_host_read_prepare(&j,&s,frame,0,0,20,10,policy,count,&id));
    assert(id==0x55 && !j.token && !s.request_id);
    assert(tt_host_read_prepare(&j,&s,frame,7,0,20,10,policy,count,&id)==TT_HOST_PREPARED);
    assert(id==0x80000000u && s.started==10);
    memcpy(before,frame,16);
    for (unsigned phase=TT_READ_PREPARED;phase<=TT_READ_DISCONNECTED;++phase) {
        s.phase=phase;
        struct tt_read_lifecycle saved=s;
        struct tt_host_read_transaction saved_j=j;
        /* Even after deadline/terminal outcome a replay is receipt-only. */
        assert(tt_host_read_prepare(&j,&s,frame,7,0,20,999,0,0,&id)==TT_HOST_REPLAY);
        assert(!memcmp(&s,&saved,sizeof s) && !memcmp(frame,before,16));
        assert(!memcmp(&j,&saved_j,sizeof j));
        assert(!tt_host_read_prepare(&j,&s,frame,7,0,21,999,policy,count,&id));
        assert(!tt_host_read_prepare(&j,&s,frame,7,1,20,999,policy,count,&id));
        assert(!tt_host_read_prepare(&j,&s,frame,6,0,20,999,policy,count,&id));
    }
    s.phase=TT_READ_PREPARED;
    assert(!tt_host_read_prepare(&j,&s,frame,8,0,20,11,policy,count,&id));
    assert(j.token==7 && s.high_water_id==0x80000000u);
    tt_read_poll(&s,30);
    assert(tt_host_read_prepare(&j,&s,frame,8,0,20,31,policy,count,&id)==TT_HOST_PREPARED);
    assert(id==0x80000001u);
    assert(!tt_host_read_prepare(&j,&s,frame,7,0,20,31,policy,count,&id));
    tt_read_policy_revoke(&s,policy,&count);
    assert(tt_host_read_prepare(&j,&s,frame,8,0,20,32,policy,count,&id)==TT_HOST_REPLAY);
    assert(s.phase==TT_READ_DISCONNECTED);
    assert(!tt_host_read_prepare(&j,&s,frame,9,0,20,32,policy,count,&id));
    /* Independent clean fixture: max host token accepted once, never wraps. */
    j=(struct tt_host_read_transaction){0}; s=(struct tt_read_lifecycle){0};
    policy[0].enabled_scalar=1; count=1;
    assert(tt_host_read_prepare(&j,&s,frame,UINT32_MAX,0,20,0,policy,count,&id)==1);
    tt_read_poll(&s,20);
    assert(!tt_host_read_prepare(&j,&s,frame,1,0,20,21,policy,count,&id));
    assert(tt_host_read_prepare(&j,&s,frame,UINT32_MAX,0,20,21,policy,count,&id)==2);
    return 0;
}
