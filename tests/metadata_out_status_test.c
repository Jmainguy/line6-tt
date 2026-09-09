#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-out-status.h"
struct model {unsigned fault,writes,prime;uint32_t descriptor[8],now;};
static uint32_t read32(void *p,uintptr_t a) {
    struct model *m=p;
    switch(a) {
    case TT_USB_CONTEXT+0x148:return 0x2000d000;
    case TT_USB_CONTEXT+0x14c:return 0x2000c800;
    case 0x2000c80c:return 0xc0;
    case 0x400061ac:return m->fault==4 && m->writes?1:0;
    case 0x400061b0:return m->fault==3?1:(m->prime && m->fault==7?1:0);
    case 0x400061b4:return 0;
    case 0x400061b8:return m->prime && m->fault!=8?1:0;
    case 0x400061bc:return m->prime && m->fault==8?1:0;
    default:assert(0);return 0;
    }
}
static int write32(void *p,uintptr_t a,uint32_t v) {
    struct model *m=p;++m->writes;
    if(m->fault==5 && m->writes==3)return 0;
    if(a>=0x2000d000 && a<0x2000d020)m->descriptor[(a-0x2000d000)/4]=v;
    else if(a==0x2000c808)assert(v==0x2000d000);
    else if(a==0x2000c80c)assert(v==0);
    else {assert(a==0x400061b0 && v==1);++m->prime;}
    return 1;
}
static uint32_t now(void *p){return ((struct model *)p)->now;}
static void barrier(void *p){(void)p;}
int main(void) {
    const struct tt_metadata_transmit_io io={{read32,write32,now},barrier};
    for(unsigned fault=0;fault<9;++fault) {
        struct tt_metadata_takeover lease={.phase=TT_TAKEOVER_CUSTOM,.epoch=9};
        struct tt_submission_state sub={0};struct tt_submission_token in,out={0};
        struct tt_metadata_prime_observer observer={0};
        assert(tt_submission_reserve(&sub,1,9,1,&in));
        assert(tt_submission_arm(&sub,1,in,9));
        struct tt_metadata_completion_status status={in,0x8000};
        assert(tt_submission_complete(&sub,1,&in));
        struct tt_setup_epoch epoch={9};
        struct tt_setup_capture capture={9,0x002a69c0,20u<<16};
        if(fault==1)status.original=0x8040;
        if(fault==2)++status.owner.serial;
        struct tt_submission_slot saved_in=sub.slot[1];struct model m={.fault=fault,.now=100};
        int result=tt_metadata_out_status_start(&lease,&sub,in,&status,&capture,&epoch,
            fault==6?0:1,10,&io,&m,&out,&observer);
        assert(!memcmp(&saved_in,&sub.slot[1],sizeof saved_in));
        if(fault==1 || fault==2 || fault==3 || fault==6) {
            assert(result==TT_META_TX_REJECT && !m.writes && !out.serial);
        } else {
            assert(out.serial==2 && sub.slot[0].token.serial==2);
            if(fault==4 || fault==5)assert(result==TT_META_TX_CANCEL && !m.prime);
            else {
                assert(result==(fault==7?TT_META_TX_WAIT:fault==8?TT_META_TX_COMPLETION:TT_META_TX_ACTIVE));
                assert(m.prime==1 && m.writes==11 && sub.slot[0].phase==TT_SUBMISSION_ARMED);
                const uint32_t expected[8]={1,0x8080,0,0,0,0,0,0};
                assert(!memcmp(m.descriptor,expected,sizeof expected));
                if(fault==7) {
                    struct tt_metadata_prime_observer original_observer=observer;
                    for(unsigned next=0;next<4;++next) {
                        struct tt_metadata_prime_observer follow=original_observer;
                        struct model later=m;
                        later.fault=next==1?8:next==3?7:0;
                        if(next==2)later.now=110;
                        unsigned observed=tt_metadata_prime_observer_step_direction(&follow,&sub,9,&io.controller,&later,0);
                        if(next==3) {
                            while(observed==TT_META_PRIME_WAIT)
                                observed=tt_metadata_prime_observer_step_direction(&follow,&sub,9,&io.controller,&later,0);
                        }
                        assert(observed==(next==0?TT_META_PRIME_ACTIVE:next==1?TT_META_PRIME_COMPLETION:TT_META_PRIME_FAILED));
                        assert(later.writes==m.writes && later.prime==m.prime);
                        assert(follow.started==100 && follow.timeout==10);
                        assert(sub.slot[0].phase==TT_SUBMISSION_ARMED);
                    }
                }
            }
            unsigned writes=m.writes;
            assert(tt_metadata_out_status_start(&lease,&sub,in,&status,&capture,&epoch,1,10,&io,&m,&out,&observer)==TT_META_TX_REJECT);
            assert(m.writes==writes);
        }
    }
}
