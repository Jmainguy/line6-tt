#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-task-accounting.h"
struct fixture {
    unsigned reads,writes,barriers,setup_reads,clocks,fail_write,setup_at,mode;
    uint32_t dtd[8],qh_link,qh_token;
    int primed;
};
static uint32_t rd(void *p,uintptr_t a) {
    struct fixture *f=p; ++f->reads;
    switch(a) {
    case 0x400061ac: return ++f->setup_reads==f->setup_at?1:0;
    case 0x400061b0: return f->mode==1 || (f->primed && f->mode==3)?0x10000:0;
    case 0x400061b8: return f->primed && f->mode!=4 && f->mode!=5?0x10000:0;
    case 0x400061b4: return 0;
    case 0x400061bc: return f->primed && f->mode==4?0x10000:0;
    case 0x10005b0c: return f->mode==2?0:0x2000d000;
    case 0x10005b10: return 0x2000c800;
    case 0x2000c84c: return f->qh_token;
    default: assert(0);return 0;
    }
}
static int wr(void *p,uintptr_t a,uint32_t v) {
    struct fixture *f=p; ++f->writes;
    /* Even a reported failure may have written: ownership must survive. */
    if(f->writes<=8) {assert(a==0x2000d020+4*(f->writes-1)); f->dtd[f->writes-1]=v;}
    else if(f->writes==9) {assert(a==0x2000c848 && v==0x2000d020);f->qh_link=v;}
    else if(f->writes==10) {assert(a==0x2000c84c);f->qh_token=v;}
    else {assert(f->writes==11 && a==0x400061b0 && v==0x10000); assert(f->barriers==1);f->primed=1;}
    return f->writes!=f->fail_write;
}
static void barrier(void *p) {struct fixture *f=p; ++f->barriers;assert(f->writes>=10);}
static uint32_t now(void *p) {struct fixture *f=p; ++f->clocks;return f->mode==6 && f->clocks>1?120:101;}
static const struct tt_metadata_transmit_io io={{rd,wr,now},barrier};
static void run(unsigned fail_write,unsigned setup_at,unsigned mode) {
    struct tt_metadata_publication pub={9,1};
    struct tt_setup_epoch epoch={9};
    struct tt_setup_capture capture={9,0x002a69c0,20u<<16};
    struct tt_submission_state sub={0}; struct tt_metadata_prime_observer observer={0};
    struct fixture f={.fail_write=fail_write,.setup_at=setup_at,.mode=mode,.qh_token=0x5a5a5a5a};
    int result=tt_metadata_transmit_start(&pub,&capture,&epoch,&sub,&observer,1,10,2,&io,&f);
    assert(pub.armed==0 && pub.generation==9);
    assert(f.writes<=11 && f.reads<=15 && f.clocks<=4 && f.barriers<=2);
    if(setup_at==1 || mode==1 || mode==2) {
        assert(result==TT_META_TX_REJECT && !f.writes && !sub.serial);
    } else {
        assert(sub.serial==1 && sub.slot[1].token.serial==1 && sub.slot[1].token.epoch==9);
        assert(sub.slot[1].phase==TT_SUBMISSION_PREPARED || sub.slot[1].phase==TT_SUBMISSION_ARMED);
        if(fail_write || setup_at || mode==5 || mode==6) assert(result==TT_META_TX_CANCEL);
        else assert(result==(mode==3?TT_META_TX_WAIT:mode==4?TT_META_TX_COMPLETION:TT_META_TX_ACTIVE));
    }
    if(fail_write) assert(f.writes==fail_write);
    if(setup_at==2) assert(f.writes==0);
    if(setup_at==3 || mode==6) assert(f.writes==10 && !f.primed);
    if(f.primed) {
        const uint32_t expected[8]={1,0x148080,0x10005a2e,0x10006000,0x10006000,0x10006000,0x10006000,0};
        assert(!memcmp(f.dtd,expected,sizeof expected));
        assert(f.qh_token==0x5a5a5a1a && sub.slot[1].phase==TT_SUBMISSION_ARMED);
    }
    struct tt_metadata_task_fields fields={TT_USB_EP0_IN_BUFFER,20};
    enum tt_metadata_task_action action=tt_metadata_task_account(TT_USB_CONTEXT,
        0x002a69c0,20u<<16,&pub,&capture,&epoch,0,&sub,&observer,result,&fields);
    if(result>=0) {
        assert(action==(enum tt_metadata_task_action)(result+1));
        assert(fields.cursor==TT_USB_EP0_IN_BUFFER+20 && fields.remaining==0);
    } else {
        assert(action==TT_META_TASK_CANCEL);
        assert(fields.cursor==TT_USB_EP0_IN_BUFFER && fields.remaining==20);
    }
    /* Same publication cannot issue again, even after a partial write error. */
    unsigned writes=f.writes;
    assert(tt_metadata_transmit_start(&pub,&capture,&epoch,&sub,&observer,1,10,2,&io,&f)==TT_META_TX_REJECT);
    assert(f.writes==writes);
}
int main(void) {
    for(unsigned mode=0;mode<7;++mode) run(0,0,mode);
    for(unsigned write=1;write<=11;++write) run(write,0,0);
    for(unsigned setup=1;setup<=5;++setup) run(0,setup,0);
    return 0;
}
