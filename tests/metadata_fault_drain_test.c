#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-fault-drain.h"
struct model {uint32_t now,flush,active,prime;unsigned out_writes,in_writes;};
static uint32_t now(void *p){return ((struct model *)p)->now;}
static uint32_t read32(void *p,uintptr_t a){struct model *m=p;
    if(a==0x400061b4)return m->flush;
    if(a==0x400061b8)return m->active;
    assert(a==0x400061b0);return m->prime;}
static int write32(void *p,uintptr_t a,uint32_t v){struct model *m=p;
    assert(a==0x400061b4 && (v==1 || v==0x10000));
    if(v==1)++m->out_writes;else ++m->in_writes;return 1;}
int main(void){
    const struct tt_cancel_io io={read32,write32,now};
    for(unsigned fault=0;fault<8;++fault){
        struct tt_metadata_fault_drain drain={0};
        struct tt_metadata_out_fault diagnostic={.latched=1,.flush_attempted=1,.owner={2,9}};
        struct tt_metadata_takeover lease={.phase=TT_TAKEOVER_FAILED,.epoch=9};
        struct tt_submission_state sub={.slot={{{2,9},2},{{1,9},3}},.serial=2,.failed=1};
        assert(tt_metadata_fault_drain_begin(&drain,&diagnostic,&lease,&sub,9,100,10,4));
        assert(!tt_metadata_fault_drain_begin(&drain,&diagnostic,&lease,&sub,9,101,10,4));
        struct model m={.now=101,.flush=(fault==1 || fault==7)?1:0,.active=fault==2?1:0};
        if(fault==3)m.now=110;
        if(fault==4)++sub.slot[0].token.serial;
        struct tt_submission_state before=sub;
        unsigned epoch=fault==5?10:9;
        enum tt_flush_result result=tt_metadata_fault_drain_step(&drain,&lease,&sub,epoch,&io,&m);
        if(fault>=3 && fault<=5)assert(result==TT_FLUSH_FAILED && !m.out_writes && !m.in_writes);
        else {
            assert(result==TT_FLUSH_PENDING && m.in_writes==1);
            assert(m.out_writes==(fault==2));
            m.flush=fault==7?1:0;m.active=0;
            if(fault==6)m.prime=1;
            result=tt_metadata_fault_drain_step(&drain,&lease,&sub,9,&io,&m);
            if(fault==7) {
                for(unsigned i=0;i<4 && result==TT_FLUSH_PENDING;++i)
                    result=tt_metadata_fault_drain_step(&drain,&lease,&sub,9,&io,&m);
                assert(result==TT_FLUSH_FAILED && !m.out_writes && m.in_writes==1);
            }
            else if(fault==6)assert(result==TT_FLUSH_FAILED); /* previously DONE OUT reactivated */
            else assert(result==TT_FLUSH_DONE);
        }
        assert(!memcmp(&sub,&before,sizeof sub) && lease.phase==TT_TAKEOVER_FAILED);
        assert(drain.flush[0].started==100 && drain.flush[1].started==100);
    }
}
