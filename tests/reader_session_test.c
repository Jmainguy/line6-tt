#include <assert.h>
#include <string.h>
#include "tt-reader-session.h"
#include "tt-read-host-transaction.h"
#include "tt-read-policy-lifetime.h"
int main(void) {
    struct tt_reader_session session={0};
    uint8_t cookie[16]={1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16}, zero[16]={0};
    assert(!tt_session_matches(&session,cookie));
    assert(!tt_session_open(&session,zero));
    assert(!memcmp(&session,&(struct tt_reader_session){0},sizeof session));
    assert(tt_session_open(&session,cookie));
    assert(tt_session_matches(&session,cookie));
    struct tt_reader_session saved=session;
    assert(!tt_session_open(&session,cookie));
    assert(!memcmp(&session,&saved,sizeof session));
    for(unsigned i=0;i<16;++i) {
        uint8_t wrong[16]; memcpy(wrong,cookie,16); wrong[i]^=0x80;
        assert(!tt_session_matches(&session,wrong));
        assert(!tt_session_open(&session,wrong));
        assert(!memcmp(&session,&saved,sizeof session));
    }
    struct tt_read_lifecycle state={0};
    struct tt_host_read_transaction journal={0};
    struct tt_scalar_read_binding policy[1]={{0x1234,3,1}};
    uint32_t count=1,id; uint8_t frame[16];
    assert(tt_session_matches(&session,cookie));
    assert(tt_host_read_prepare(&journal,&state,frame,1,0,20,0,policy,count,&id)==1);
    tt_session_close(&session);
    tt_read_policy_revoke(&state,policy,&count);
    assert(!tt_session_matches(&session,cookie));
    assert(!tt_session_open(&session,cookie));
    assert(state.phase==TT_READ_DISCONNECTED && state.high_water_id==id && journal.token==1);
    tt_session_close(&session);
    /* Independent simulated fresh boot: old operations fail until explicit
     * OPEN. This does NOT prove stock startup clears the installed RAM region.
     */
    struct tt_reader_session reboot={0};
    assert(!tt_session_matches(&reboot,cookie));
    uint8_t fresh[16]={0x42};
    assert(tt_session_open(&reboot,fresh));
    assert(!tt_session_matches(&reboot,cookie));
    assert(tt_session_matches(&reboot,fresh));
    for(unsigned phase=2;phase<10;++phase) {
        reboot.phase=phase;
        assert(!tt_session_matches(&reboot,fresh));
        assert(!tt_session_open(&reboot,fresh));
    }
    return 0;
}
