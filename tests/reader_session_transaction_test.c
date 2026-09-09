#include <assert.h>
#include <string.h>
#include "tt-reader-session-transaction.h"
struct fixture {
    struct tt_reader_session session;
    struct tt_host_read_transaction journal;
    struct tt_read_lifecycle state;
    struct tt_scalar_read_binding policy[1];
    uint32_t count, id;
    uint8_t frame[16];
};
static int prepare(struct fixture *f, const uint8_t *data, size_t length) {
    return tt_session_read_prepare(&f->session,&f->journal,&f->state,f->frame,
                                  data,length,10,f->policy,f->count,&f->id);
}
int main(void) {
    /* Enumeration resets before OPEN leave the pristine reader usable. */
    struct fixture boot; memset(&boot,0,sizeof boot);
    struct fixture pristine=boot;
    for(unsigned reset=0;reset<3;++reset) {
        tt_session_read_close(&boot.session,&boot.state,boot.policy,&boot.count);
        assert(!memcmp(&boot,&pristine,sizeof boot));
    }
    uint8_t cookie[16]; memset(cookie,0x42,16);
    assert(tt_session_open(&boot.session,cookie));
    tt_session_read_close(&boot.session,&boot.state,boot.policy,&boot.count);
    assert(boot.session.phase==TT_SESSION_CLOSED);
    assert(!tt_session_open(&boot.session,cookie)); /* reset after OPEN is terminal */
    /* Every independently non-pristine field defeats the exception. */
    for(unsigned field=0;field<5;++field) {
        boot=pristine;
        if(field==0) boot.session.phase=TT_SESSION_CLOSED;
        if(field==1) boot.state.phase=TT_READ_PREPARED;
        if(field==2) boot.state.high_water_id=0x80000000u;
        if(field==3) boot.state.request_id=0x80000000u;
        if(field==4) boot.count=1;
        tt_session_read_close(&boot.session,&boot.state,boot.policy,&boot.count);
        assert(boot.session.phase==TT_SESSION_CLOSED && boot.count==0);
    }
    struct fixture f; memset(&f,0,sizeof f);
    f.policy[0]=(struct tt_scalar_read_binding){0x1234,3,1};
    f.count=1; f.id=0x55; memset(f.frame,0xa5,16);
    uint8_t request[32]; memset(request,0x42,16);
    const uint8_t body[16]={'R','D','P','1',7,0,0,0,0,0,0,0,20,0,0,0};
    memcpy(request+16,body,16);
    struct fixture saved=f;
    assert(!prepare(&f,request,32)); /* no OPEN, no mutation */
    assert(!memcmp(&f,&saved,sizeof f));
    assert(tt_session_open(&f.session,request));
    saved=f;
    for(unsigned i=0;i<16;++i) {
        request[i]^=1;
        assert(!prepare(&f,request,32));
        assert(!memcmp(&f,&saved,sizeof f));
        request[i]^=1;
    }
    for(unsigned length=0;length<=33;++length) if(length!=32) {
        assert(!prepare(&f,request,length));
        assert(!memcmp(&f,&saved,sizeof f));
    }
    assert(!prepare(&f,NULL,32));
    assert(!memcmp(&f,&saved,sizeof f));
    assert(prepare(&f,request,32)==TT_HOST_PREPARED);
    assert(f.id==0x80000000u && f.state.started==10 && f.journal.token==7);
    saved=f;
    assert(prepare(&f,request,32)==TT_HOST_REPLAY);
    assert(!memcmp(&f,&saved,sizeof f));
    request[28]=21; /* same token, conflicting timeout */
    assert(!prepare(&f,request,32));
    assert(!memcmp(&f,&saved,sizeof f));
    request[28]=20;
    tt_session_read_close(&f.session,&f.state,f.policy,&f.count);
    assert(f.session.phase==TT_SESSION_CLOSED && f.count==0);
    assert(f.state.phase==TT_READ_DISCONNECTED);
    assert(f.state.high_water_id==saved.state.high_water_id);
    assert(!memcmp(&f.journal,&saved.journal,sizeof f.journal));
    assert(!memcmp(f.frame,saved.frame,16));
    assert(!f.policy[0].enabled_scalar && !f.policy[0].object_handle);
    saved=f;
    assert(!prepare(&f,request,32)); /* old receipt cannot bypass CLOSED */
    request[20]=8;
    assert(!prepare(&f,request,32)); /* new token cannot bypass CLOSED */
    assert(!memcmp(&f,&saved,sizeof f));
    assert(!tt_session_open(&f.session,request));
    tt_session_read_close(&f.session,&f.state,f.policy,&f.count);
    assert(!memcmp(&f,&saved,sizeof f));
    return 0;
}
