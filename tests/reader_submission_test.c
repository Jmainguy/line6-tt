#include <assert.h>
#include <string.h>
#include "tt-reader-submission.h"
_Static_assert(sizeof(struct tt_submission_state)==32,"submission state size");
int main(void) {
    for(unsigned direction=0;direction<2;++direction) {
        struct tt_submission_state s={0};
        struct tt_submission_token a={0},b={0},completion={0};
        assert(!tt_submission_reserve(&s,direction,1,1,&a));
        assert(!tt_submission_reserve(&s,direction,7,0,&a));
        assert(tt_submission_reserve(&s,direction,7,1,&a));
        assert(tt_submission_reserve(&s,1-direction,7,1,&b));
        assert(a.serial!=b.serial);
        struct tt_submission_state before=s;
        assert(!tt_submission_reserve(&s,direction,8,1,&completion));
        assert(!memcmp(&before,&s,sizeof(s))); /* reset cannot authorize reuse */
        assert(!tt_submission_arm(&s,direction,a,8));
        assert(!memcmp(&before,&s,sizeof(s))); /* invalidated build stays held */
        assert(tt_submission_arm(&s,direction,a,7));
        assert(!tt_submission_arm(&s,direction,a,7));
        assert(tt_submission_arm(&s,1-direction,b,7));
        assert(tt_submission_complete(&s,direction,&completion));
        assert(completion.epoch==7 && completion.serial==a.serial);
        assert(!tt_submission_release(&s,direction,a,0));
        assert(!tt_submission_release(&s,direction,b,1));
        assert(tt_submission_release(&s,direction,a,1));
        assert(s.slot[1-direction].token.serial==b.serial);
        assert(tt_submission_reserve(&s,direction,7,1,&completion));
        assert(completion.serial>a.serial && completion.epoch==a.epoch);
        assert(!tt_submission_release(&s,direction,a,1)); /* old task tail */
        assert(tt_submission_release(&s,direction,completion,1)); /* cancelled */
        assert(tt_submission_complete(&s,1-direction,&completion));
        before=s;
        assert(!tt_submission_complete(&s,1-direction,&completion) && s.failed);
        assert(!memcmp(before.slot,s.slot,sizeof(s.slot)));
        assert(!tt_submission_release(&s,1-direction,b,1));
    }
    struct tt_submission_state s={.serial=UINT32_MAX-2};
    struct tt_submission_token token={0};
    assert(tt_submission_reserve(&s,0,2,1,&token));
    assert(token.serial==UINT32_MAX-1);
    assert(tt_submission_release(&s,0,token,1));
    assert(!tt_submission_reserve(&s,0,2,1,&token) && s.failed);
    s=(struct tt_submission_state){0};
    assert(!tt_submission_complete(&s,0,&token) && s.failed);
    s=(struct tt_submission_state){0};
    assert(tt_submission_reserve(&s,0,2,1,&token));
    assert(!tt_submission_complete(&s,0,&token) && s.failed); /* before PRIME */
    s=(struct tt_submission_state){0};
    s.slot[0].phase=99;
    assert(!tt_submission_valid(&s) && s.failed);
    s=(struct tt_submission_state){0};
    assert(!tt_submission_reserve(&s,2,2,1,&token));
    assert(!tt_submission_reserve(&s,0,2,2,&token));
    assert(!tt_submission_reserve(&s,0,UINT32_MAX,1,&token));
    assert(!tt_submission_reserve(0,0,2,1,&token));
    assert(!tt_submission_reserve(&s,0,2,1,0));
    return 0;
}
