#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-out-contain.h"
struct model {unsigned mask,initial,fail,flushes,acks,wakes;uint32_t bits;struct tt_metadata_out_fault *fault;};
static uint32_t enter(void *p){struct model *m=p;uint32_t old=m->mask;m->mask=1;return old;}
static void leave(void *p,uint32_t mask){struct model *m=p;assert(m->mask==1);m->mask=mask;}
static int read32(void *p,uintptr_t a,uint32_t *v){struct model *m=p;assert(m->mask && a==0x400061bc);*v=m->bits;return m->fail!=1;}
static int write32(void *p,uintptr_t a,uint32_t v){
    struct model *m=p;assert(m->mask && v==1 && m->fault->latched);
    if(a==0x400061b4){assert(m->fault->flush_attempted);++m->flushes;return m->fail!=2;}
    assert(a==0x400061bc);++m->acks;if(m->fail==3)return 0;m->bits&=~v;return 1;
}
static int signal(void *p){struct model *m=p;assert(m->mask==m->initial);++m->wakes;return m->fail!=4;}
int main(void){
    const struct tt_metadata_out_irq_ops ops={enter,leave,read32,write32,signal};
    for(unsigned mask=0;mask<2;++mask)for(unsigned fail=0;fail<5;++fail){
        struct tt_metadata_out_fault fault={0};struct tt_metadata_takeover lease={.phase=TT_TAKEOVER_CUSTOM,.epoch=9};
        struct tt_submission_state sub={.slot={{{2,9},TT_SUBMISSION_ARMED},{{1,9},TT_SUBMISSION_DONE}},.serial=2};
        struct tt_reader_events events={.active={1,9,3},.serial=9,.count=8};
        struct tt_submission_state saved=sub;struct tt_reader_events saved_events=events;
        struct model m={mask,mask,fail,0,0,0,0x90009,&fault};
        assert(tt_metadata_out_contain(&fault,&lease,&sub,&events,0,&ops,&m)==!fail);
        assert(lease.phase==TT_TAKEOVER_FAILED && lease.epoch==9 && sub.failed && events.failed);
        assert(!memcmp(sub.slot,saved.slot,sizeof sub.slot) && sub.serial==saved.serial);
        saved_events.failed=1;assert(!memcmp(&events,&saved_events,sizeof events));
        assert(fault.owner.serial==2 && fault.owner.epoch==9);
        assert(fault.errors==(fail?1u<<(fail-1):0));
        assert(m.flushes==1 && m.wakes==1 && m.acks==(fail==1?0:1));
        assert((m.bits&0x90008)==0x90008);
        uint32_t initial=fault.initial_complete;
        /* A later observed bit can be acknowledged, but no second FLUSH or
         * notification attempt and no overwrite of first-failure evidence. */
        m.fail=0;m.bits|=1;
        tt_metadata_out_contain(&fault,&lease,&sub,&events,0,&ops,&m);
        assert(m.flushes==1 && m.wakes==1 && m.bits==0x90008);
        assert(fault.initial_complete==initial && m.mask==mask);
    }
    for(unsigned mask=0;mask<2;++mask){
        struct tt_metadata_out_fault fault={0};
        struct tt_metadata_takeover lease={.phase=TT_TAKEOVER_CUSTOM,.epoch=9};
        struct tt_submission_state sub={.slot={{{2,9},TT_SUBMISSION_ARMED},{{1,9},TT_SUBMISSION_DONE}},.serial=2};
        struct tt_reader_events events={.active={1,9,3},.serial=1};
        struct model m={mask,mask,0,0,0,0,0x90009,&fault};
        assert(!tt_metadata_out_contain(&fault,&lease,&sub,&events,1,&ops,&m));
        assert(lease.phase==TT_TAKEOVER_FAILED && sub.failed && events.failed);
        assert(!fault.flush_attempted && !m.flushes && !m.acks && m.wakes==1);
        struct tt_metadata_out_fault first=fault;
        assert(!tt_metadata_out_contain(&fault,&lease,&sub,&events,UINT32_MAX,&ops,&m));
        assert(!memcmp(&first,&fault,sizeof fault) && !m.flushes && !m.acks && m.wakes==1);
        /* Model writer exit. This is not a scheduler or writer-return test. */
        assert(tt_metadata_out_contain(&fault,&lease,&sub,&events,0,&ops,&m));
        first.flush_attempted=1;
        assert(!memcmp(&first,&fault,sizeof fault));
        assert(m.flushes==1 && m.acks==1 && m.wakes==1 && m.mask==mask);
        assert(m.bits==0x90008 && sub.slot[0].phase==TT_SUBMISSION_ARMED);
    }
}
