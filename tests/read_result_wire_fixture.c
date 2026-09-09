#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "tt-reader-session-wire.h"
int main(void) {
    uint8_t storage[38], *bytes=storage+1, saved[36];
    struct tt_reader_session session={0};
    uint8_t cookie[16]; memset(cookie,0x42,16);
    assert(tt_session_open(&session,cookie));
    assert(tt_session_status_encode(&session,bytes));
    assert(fwrite(bytes,1,24,stdout)==24);
    for (unsigned phase=0;phase<=6;++phase) {
        struct tt_read_result r={phase,0x80000000u,0,phase==3?0xdeadbeefu:0};
        assert(tt_session_result_encode(&session,bytes,&r));
        assert(fwrite(bytes,1,36,stdout)==36);
    }
    struct tt_read_result r={3,0x80000000u,INT32_MIN,0};
    assert(tt_session_result_encode(&session,bytes,&r)); assert(fwrite(bytes,1,36,stdout)==36);
    memcpy(saved,bytes,36); r.value_bits=1;
    assert(!tt_session_result_encode(&session,bytes,&r) && !memcmp(bytes,saved,36));
    r.value_bits=0;
    struct tt_host_read_transaction j={0xfedcba98u,15,1234,0x80000001u};
    assert(tt_session_receipt_encode(&session,bytes,&j));
    assert(fwrite(bytes,1,36,stdout)==36);
    memcpy(saved,bytes,36);
    for(unsigned field=0;field<4;++field) {
        struct tt_host_read_transaction bad=j;
        if(field==0) bad.token=0;
        if(field==1) bad.selector=16;
        if(field==2) bad.timeout=0x80000000u;
        if(field==3) bad.request_id=UINT32_MAX;
        assert(!tt_session_receipt_encode(&session,bytes,&bad) && !memcmp(bytes,saved,36));
    }
    assert(!tt_session_result_encode(NULL,bytes,&r));
    assert(!tt_session_result_encode(&session,NULL,&r));
    assert(!tt_session_result_encode(&session,bytes,NULL));
    assert(!tt_session_receipt_encode(NULL,bytes,&j));
    assert(!tt_session_receipt_encode(&session,NULL,&j));
    assert(!tt_session_receipt_encode(&session,bytes,NULL));
    assert(!memcmp(bytes,saved,36));
    const uint32_t phases[]={TT_SESSION_UNBOUND,TT_SESSION_CLOSED,UINT32_MAX};
    for(unsigned i=0;i<3;++i) {
        session.phase=phases[i];
        assert(!tt_session_result_encode(&session,bytes,&r));
        assert(!tt_session_receipt_encode(&session,bytes,&j));
        assert(!memcmp(bytes,saved,36));
        assert(session.phase==phases[i] && !memcmp(session.cookie,cookie,16));
    }
    assert(!tt_session_status_encode(&session,bytes));
    assert(!tt_session_status_encode(NULL,bytes));
    assert(!tt_session_status_encode(&session,NULL));
    assert(!memcmp(bytes,saved,36));
    for(unsigned phase=0;phase<=2;++phase) {
        session.phase=phase;
        assert(tt_session_status_encode(&session,bytes));
        assert(fwrite(bytes,1,24,stdout)==24);
    }
    return 0;
}
