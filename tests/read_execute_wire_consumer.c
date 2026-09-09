#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "tt-reader-session-transaction.h"
static unsigned barriers;
static void barrier(void) { ++barriers; }
int main(void) {
    uint8_t buffer[26], *request=buffer+1;
    assert(fread(request,1,24,stdin)==24 && getchar()==EOF);
    struct tt_reader_session session={0};
    uint8_t cookie[16]; memset(cookie,0x42,16);
    assert(tt_session_open(&session,cookie));
    struct tt_read_lifecycle read={0};
    assert(tt_read_prepare(&read,0x80000001u,100,20));
    struct tt_read_lifecycle saved=read;
    struct tt_frame_admission owner={0};
    uint32_t meta[8]={0x10008a0c,512,0,0,0,0,0,0};
    uint8_t storage[512]={0}, frame[16]={0,0,0,0,1,0,0,0x80};
    /* All rejected envelope bytes must fail BEFORE following any ring/frame
     * pointer or mutating an expired read: null backends, now beyond deadline.
     */
    for(unsigned i=0;i<24;++i) {
        request[i]^=1;
        assert(tt_session_read_submit(&session,&read,0,request,24,999,1,0,0,0,0)==-2);
        assert(!memcmp(&read,&saved,sizeof read));
        request[i]^=1;
    }
    for(unsigned n=0;n<=25;++n) if(n!=24) {
        assert(tt_session_read_submit(&session,&read,0,request,n,999,1,0,0,0,0)==-2);
        assert(!memcmp(&read,&saved,sizeof read));
    }
    owner.stock_active=1;
    assert(tt_session_read_submit(&session,&read,&owner,request,24,101,1,meta,storage,frame,barrier)==0);
    assert(!memcmp(&read,&saved,sizeof read) && !barriers && !meta[7]);
    owner.stock_active=0;
    assert(tt_session_read_submit(&session,&read,&owner,request,24,102,1,meta,storage,frame,barrier)==16);
    assert(read.phase==TT_READ_INFLIGHT && meta[7]==16 && barriers==1);
    assert(!memcmp(storage,frame,16));
    assert(tt_session_read_submit(&session,&read,0,request,24,103,1,0,0,0,0)==-2);
    assert(meta[7]==16 && barriers==1);
    assert(tt_read_reply(&read,104,0x80000001u,0,42));
    assert(tt_read_prepare(&read,0x80000002u,110,20));
    saved=read;
    assert(tt_session_read_submit(&session,&read,0,request,24,111,1,0,0,0,0)==-2);
    assert(!memcmp(&read,&saved,sizeof read)); /* old ID cannot execute new work */
    request[20]=2;
    tt_session_close(&session);
    assert(tt_session_read_submit(&session,&read,0,request,24,111,1,0,0,0,0)==-2);
    assert(!memcmp(&read,&saved,sizeof read));
    return 0;
}
