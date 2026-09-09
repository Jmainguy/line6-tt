/* Native integration model: flush DONE is not completion retirement proof. */
#include <assert.h>
#include <string.h>
#include "tt-reader-owned-flush.h"
#include "tt-reader-completion.h"
struct fixture { uint32_t bit; unsigned writes; };
static uint32_t read32(void *p,uintptr_t address) {
    (void)p;
    assert(address==0x400061b4 || address==0x400061b8 || address==0x400061b0);
    return 0;
}
static int write32(void *p,uintptr_t address,uint32_t value) {
    struct fixture *f=p;
    assert(address==0x400061b4 && value==f->bit);
    ++f->writes; return 1;
}
static uint32_t now(void *p) { (void)p; return 0; }
static const struct tt_cancel_io io={read32,write32,now};
int main(void) {
    for(unsigned d=0;d<2;++d) for(unsigned claimed=0;claimed<2;++claimed) {
        struct fixture f={.bit=1u<<(16*d)};
        struct tt_submission_state sub={0};
        struct tt_reader_events events={0};
        struct tt_completion_bindings binding={0};
        struct tt_submission_token token,other,resolved;
        struct tt_reader_event event={0};
        struct tt_owned_flush attempt={0};
        assert(tt_submission_reserve(&sub,d,7,1,&token));
        assert(tt_submission_arm(&sub,d,token,7));
        assert(tt_submission_reserve(&sub,1-d,7,1,&other));
        assert(tt_submission_arm(&sub,1-d,other,7));
        assert(tt_owned_flush_begin(&attempt,&sub,d,token,8,0,10,5));
        assert(tt_owned_flush_step(&attempt,&sub,8,&io,&f)==TT_FLUSH_PENDING);
        /* Completion occurs while the task yielded between flush steps. */
        assert(tt_completion_publish(&sub,&events,&binding,d));
        assert(tt_completion_publish(&sub,&events,&binding,1-d));
        if(claimed) assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        struct tt_reader_events saved_events=events;
        struct tt_submission_state saved_sub=sub;
        struct tt_completion_bindings saved_binding=binding;
        assert(tt_owned_flush_step(&attempt,&sub,8,&io,&f)==TT_FLUSH_DONE);
        assert(f.writes==1);
        assert(!memcmp(&events,&saved_events,sizeof events));
        assert(!memcmp(&sub,&saved_sub,sizeof sub));
        assert(!memcmp(&binding,&saved_binding,sizeof binding));
        if(!claimed) assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        assert(tt_completion_resolve(&sub,&events,&binding,&event,&resolved));
        assert(resolved.serial==token.serial && resolved.epoch==7);
        assert(!tt_completion_retire(&sub,&events,&binding,&event,0));
        /* Fixture supplies INDEPENDENT quiescence/pending-bit evidence here;
         * it is not derived from flush result and not implemented by this test. */
        assert(tt_completion_retire(&sub,&events,&binding,&event,1));
        assert(sub.slot[d].phase==TT_SUBMISSION_IDLE);
        assert(sub.slot[1-d].token.serial==other.serial && binding.event_serial[1-d]);
        assert(events.count==1);
        /* Old flush remains non-restartable even after software retirement. */
        assert(!tt_owned_flush_begin(&attempt,&sub,d,token,8,0,10,5));
    }
    return 0;
}
