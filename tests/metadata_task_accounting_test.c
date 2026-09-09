#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-task-accounting.h"
int main(void) {
    for(int result=-2;result<=3;++result) for(unsigned fault=0;fault<12;++fault) {
        struct tt_metadata_publication pub={9,0};
        struct tt_setup_epoch epoch={9};
        struct tt_setup_capture capture={9,0x002a69c0,20u<<16};
        struct tt_submission_state sub={0};
        sub.slot[1]=(struct tt_submission_slot){{1,9},TT_SUBMISSION_ARMED};sub.serial=1;
        struct tt_metadata_prime_observer obs={.owner={1,9},.result=(enum tt_metadata_prime_result)result};
        struct tt_metadata_task_fields fields={TT_USB_EP0_IN_BUFFER,20},before;
        uint32_t setup0=0x002a69c0,setup1=20u<<16,pending=0;uintptr_t context=TT_USB_CONTEXT;
        if(fault==1) ++context;
        if(fault==2) setup0^=0x80;
        if(fault==3) setup1=0;
        if(fault==4) pub.armed=1;
        if(fault==5) epoch.current=10;
        if(fault==6) pending=1;
        if(fault==7) sub.slot[1].phase=TT_SUBMISSION_PREPARED;
        if(fault==8) ++obs.owner.serial;
        if(fault==9) obs.result=TT_META_PRIME_FAILED;
        if(fault==10) ++fields.cursor;
        if(fault==11) --fields.remaining;
        before=fields;struct tt_submission_state sub_before=sub;
        enum tt_metadata_task_action action=tt_metadata_task_account(context,setup0,setup1,
            &pub,&capture,&epoch,pending,&sub,&obs,result,&fields);
        if(!fault && result>=0 && result<=2) {
            assert(action==(enum tt_metadata_task_action)(result+1));
            assert(fields.cursor==TT_USB_EP0_IN_BUFFER+20 && fields.remaining==0);
            before=fields;
            assert(tt_metadata_task_account(context,setup0,setup1,&pub,&capture,&epoch,
                pending,&sub,&obs,result,&fields)==TT_META_TASK_CANCEL);
            assert(!memcmp(&before,&fields,sizeof fields));
        } else {
            assert(action==TT_META_TASK_CANCEL);
            assert(!memcmp(&before,&fields,sizeof fields));
        }
        assert(!memcmp(&sub_before,&sub,sizeof sub));
    }
    /* Unclaimed traffic does not inspect any metadata pointers or TX status. */
    for(unsigned request=0;request<256;++request) if(request!=0x69)
        assert(tt_metadata_task_account(0,0x002a00c0|(request<<8),0,0,0,0,0,0,0,-1,0)==TT_META_TASK_LEGACY);
    for(unsigned command=0;command<256;++command) if(command!=0x2a)
        assert(tt_metadata_task_account(0,(command<<16)|0x69c0,0,0,0,0,0,0,0,-1,0)==TT_META_TASK_LEGACY);
    assert(tt_metadata_task_account(TT_USB_CONTEXT,0x002a69c0,20u<<16,0,0,0,0,0,0,1,0)==TT_META_TASK_CANCEL);
    return 0;
}
