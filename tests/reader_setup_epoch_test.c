#include <assert.h>
#include "tt-reader-setup-epoch.h"
#include "tt-reader-cancel.h"
/* Model only the recovered single-slot admission rule, not RTOS execution. */
struct mailbox { unsigned busy,event; };
static int deliver(struct mailbox *m,unsigned event) {
    if(m->busy) return 0;
    m->event=event;
    m->busy=1;
    return 1;
}
int main(void) {
    struct tt_setup_epoch epoch={0};
    struct tt_reader_cancel_timed cancel;
    assert(!tt_setup_matches(&epoch,0));
    uint32_t captured=tt_setup_observe(&epoch);
    assert(captured==1 && tt_setup_matches(&epoch,captured));
    /* The bus-reset hook uses the same saturating advance, not close/zero.
     * Repeated enumeration resets invalidate captures without blocking the
     * next SETUP. Reader session closure is handled independently.
     */
    for(unsigned reset=0;reset<3;++reset) {
        captured=epoch.current;
        tt_cancel_begin_timed(&cancel,captured,4,0,10);
        assert(tt_setup_observe(&epoch)==captured+1);
        assert(!tt_setup_matches(&epoch,captured));
        assert(tt_cancel_step_timed(&cancel,epoch.current,1,0,0,0)==TT_CANCEL_FAILED);
    }
    captured=tt_setup_observe(&epoch);
    assert(tt_setup_matches(&epoch,captured));
    /* A replacement is observed before attempting mailbox delivery. Model
     * both acceptance and rejection: neither may keep the old identity valid.
     */
    for(unsigned mailbox_busy=0;mailbox_busy<2;++mailbox_busy) {
        captured=epoch.current;
        tt_cancel_begin_timed(&cancel,captured,4,0,10);
        assert(tt_cancel_step_timed(&cancel,epoch.current,1,0,0,1)==TT_CANCEL_FLUSH);
        struct mailbox mailbox={mailbox_busy,2};
        uint32_t replacement=tt_setup_observe(&epoch);
        int delivered=deliver(&mailbox,1);
        assert(replacement==captured+1);
        assert(!tt_setup_matches(&epoch,captured));
        assert(tt_cancel_step_timed(&cancel,epoch.current,2,0,0,0)==TT_CANCEL_FAILED);
        assert(delivered==(mailbox_busy==0));
        assert(mailbox.event==(mailbox_busy?2u:1u));
    }
    /* Never recycle a generation at overflow; even the final valid capture
     * becomes invalid and cannot be revived by subsequent SETUP events.
     */
    epoch.current=UINT32_MAX-2;
    captured=tt_setup_observe(&epoch);
    assert(captured==UINT32_MAX-1 && tt_setup_matches(&epoch,captured));
    assert(tt_setup_observe(&epoch)==0);
    assert(!tt_setup_matches(&epoch,captured));
    assert(!tt_setup_matches(&epoch,UINT32_MAX));
    for(unsigned i=0;i<16;++i) assert(tt_setup_observe(&epoch)==0);
    epoch.current=17;
    tt_setup_close(&epoch);
    assert(!tt_setup_matches(&epoch,17));
    assert(tt_setup_observe(&epoch)==0);
}
