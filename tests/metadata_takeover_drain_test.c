#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-takeover-drain.h"
struct hw {uint32_t complete,setup,active,now,wrote;unsigned writes;int sticky;};
static uint32_t read32(void *p,uintptr_t a) {
    struct hw *h=p;
    switch(a){case 0x400061ac:return h->setup;case 0x400061b8:return h->active;
    case 0x400061bc:return h->complete;case 0x400061b0:case 0x400061b4:return 0;
    default:assert(0);return 0;}
}
static int write32(void *p,uintptr_t a,uint32_t v) {
    struct hw *h=p;assert(a==0x400061bc && v && !(v&~0x10001u));
    ++h->writes;h->wrote=v;if(!h->sticky)h->complete&=~v;return 1;
}
static uint32_t now(void *p){return ((struct hw *)p)->now;}
int main(void) {
    struct tt_cancel_io io={read32,write32,now};
    for(unsigned fault=0;fault<10;++fault) for(unsigned bits=0;bits<4;++bits) {
        struct tt_metadata_takeover s={.phase=TT_TAKEOVER_DRAIN,.epoch=9};
        for(unsigned d=0;d<2;++d)s.flush[d]=(struct tt_flush_state){9,100,10,2,1,d,TT_FLUSH_DONE};
        struct tt_submission_state sub={0};struct tt_completion_bindings bindings={0};
        struct tt_reader_events events={0};struct tt_reader_event setup;
        assert(tt_events_push(&events,9,1));assert(tt_events_claim(&events,&setup)==TT_EVENT_TAKEN);
        if(fault==1)assert(tt_events_push(&events,8,3));
        if(fault==2)++setup.serial;
        if(fault==3)bindings.event_serial[1]=1;
        struct hw hw={.complete=0x80008u|(bits&1)|((bits&2)?0x10000:0),.now=100};
        if(fault==4)hw.setup=1;
        if(fault==5)hw.active=1;
        if(fault==6)hw.now=110;
        if(fault==7)hw.sticky=1;
        struct tt_reader_events saved=events;uint32_t ack=0xdeadbeef;
        unsigned result=tt_takeover_drain(&s,&sub,&events,&bindings,&setup,9,
            fault==8, fault==9?0:1,&io,&hw,&ack);
        assert(!memcmp(&events,&saved,sizeof events));
        assert((hw.complete&0x80008u)==0x80008u);
        if(!fault || fault==7) {
            assert(result==((fault==7 && bits)?TT_DRAIN_WAIT:TT_DRAIN_READY));
            assert(ack==((bits&1)|((bits&2)?0x10000:0)));
            assert(hw.writes==(bits!=0));assert(s.phase==TT_TAKEOVER_DRAIN);
            if(fault==7 && bits) {
                assert(tt_takeover_drain(&s,&sub,&events,&bindings,&setup,9,0,1,
                    &io,&hw,&ack)==TT_DRAIN_WAIT);
                unsigned writes=hw.writes;
                assert(tt_takeover_drain(&s,&sub,&events,&bindings,&setup,9,0,1,
                    &io,&hw,&ack)==TT_DRAIN_REJECT);
                assert(s.phase==TT_TAKEOVER_FAILED && hw.writes==writes);
                assert(!memcmp(&events,&saved,sizeof events));
            }
        } else {assert(result==TT_DRAIN_REJECT);assert(!hw.writes);}
    }
    return 0;
}
