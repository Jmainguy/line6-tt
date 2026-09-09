#include <assert.h>
#include "tt-reader-captured-dispatch.h"
#include "tt-reader-events.h"
_Static_assert(TT_SETUP_BOOT_EPOCH==1,"test requires boot-only generation");
int main(void) {
    struct tt_setup_epoch epoch={TT_SETUP_BOOT_EPOCH};
    struct tt_setup_capture capture={0};
    struct tt_reader_events events={0};
    struct tt_reader_event event={0};
    /* All known notification codes have a valid identity before SETUP.
     * This checks transport retention only, not whether dispatch is safe. */
    for(unsigned code=1;code<=7;++code)
        assert(tt_events_push(&events,epoch.current,code));
    for(unsigned code=1;code<=7;++code) {
        assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        assert(event.code==code && event.epoch==1);
        assert(tt_events_current(&events,event.serial,epoch.current));
        assert(tt_events_finish(&events,event.serial));
    }
    assert(!events.failed && !events.count);
    assert(!tt_setup_matches(&epoch,0) && !tt_setup_matches(&epoch,1));
    /* Even a forged boot-generation capture and an otherwise coherent copy
     * cannot grant request authority before an observation advances epoch. */
    capture=(struct tt_setup_capture){1,0x1234,0x5678};
    assert(!tt_setup_capture_matches(&capture,&epoch,0,0x1234,0x5678));
    assert(!tt_setup_capture_commit(&capture,&epoch,1,0x1234,0x5678,8,0,0));
    assert(!capture.generation && !capture.setup0 && !capture.setup1);
    assert(tt_events_push(&events,1,4));
    assert(tt_setup_observe(&epoch)==2);
    assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
    assert(!tt_events_current(&events,event.serial,epoch.current));
    assert(tt_events_finish(&events,event.serial));
    assert(tt_setup_capture_commit(&capture,&epoch,2,0x1234,0x5678,8,0,0));
    assert(tt_setup_capture_matches(&capture,&epoch,0,0x1234,0x5678));
    assert(!tt_setup_capture_matches(&capture,&epoch,1,0x1234,0x5678));
    assert(tt_setup_observe(&epoch)==3); /* reset or replacement SETUP */
    assert(!tt_setup_capture_matches(&capture,&epoch,0,0x1234,0x5678));
    epoch.current=UINT32_MAX-1;
    assert(tt_setup_matches(&epoch,UINT32_MAX-1));
    assert(tt_setup_observe(&epoch)==0 && epoch.current==UINT32_MAX);
    assert(!tt_setup_matches(&epoch,UINT32_MAX));
    assert(!tt_events_push(&events,epoch.current,1) && events.failed);
    assert(tt_setup_observe(&epoch)==0); /* never wrap back to boot identity */
    return 0;
}
