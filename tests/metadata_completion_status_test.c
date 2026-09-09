#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-completion-status.h"
int main(void) {
    _Static_assert(sizeof(struct tt_metadata_completion_status)==12,"status record ABI");
    const uint32_t statuses[]={0,0x8000,0x80,0x40,0x20,8,0xc0,0x10000,0x148000,0x7fff0000,0xffffffff};
    for(unsigned i=0;i<sizeof(statuses)/sizeof(*statuses);++i) {
        struct tt_submission_state sub={.slot={[1]={{1,9},TT_SUBMISSION_ARMED}},.serial=1};
        struct tt_submission_token token={1,9};
        struct tt_metadata_completion_status status={0};
        assert(!tt_metadata_status_success(&status,token));
        assert(tt_metadata_status_capture(&status,&sub,token,statuses[i],1));
        assert(status.original==statuses[i]);
        assert(tt_metadata_status_success(&status,token)==(i<2));
        struct tt_metadata_completion_status before=status;
        assert(!tt_metadata_status_capture(&status,&sub,token,0x8000,1));
        assert(!memcmp(&status,&before,sizeof(status)));
        assert(!tt_metadata_status_success(&status,(struct tt_submission_token){2,9}));
        assert(!tt_metadata_status_success(&status,(struct tt_submission_token){1,10}));
        assert(sub.slot[1].phase==TT_SUBMISSION_ARMED && !sub.failed);
    }
    for(unsigned fault=0;fault<9;++fault) {
        struct tt_submission_state sub={.slot={[1]={{1,9},TT_SUBMISSION_ARMED}},.serial=1};
        struct tt_submission_token expected={1,9};
        struct tt_metadata_completion_status status={0};
        int proof=1;
        if(fault==0) proof=0;
        if(fault==1) proof=2;
        if(fault==2) expected.serial=2;
        if(fault==3) expected.epoch=10;
        if(fault==4) sub.slot[1].phase=TT_SUBMISSION_PREPARED;
        if(fault==5) sub.slot[1].phase=TT_SUBMISSION_DONE;
        if(fault==6) status.original=1;
        if(fault==7) status.owner.serial=1;
        if(fault==8) status.owner.epoch=9;
        struct tt_metadata_completion_status before=status;
        assert(!tt_metadata_status_capture(&status,&sub,expected,0x8000,proof));
        assert(!memcmp(&status,&before,sizeof(status)));
    }
    assert(!tt_metadata_status_success(0,(struct tt_submission_token){1,9}));
    assert(!tt_metadata_status_capture(0,0,(struct tt_submission_token){1,9},0,1));
    return 0;
}
