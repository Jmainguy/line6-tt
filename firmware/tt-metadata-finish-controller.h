/* Fresh bounded veto before successful retirement. Caller retains the common
 * guard and exclusive ownership through the subsequent finish call. This does
 * NOT infer descriptor attribution or exclude concurrent software producers.
 * No result is a reusable permission token; never cache it across scheduling.
 */
#ifndef TT_METADATA_FINISH_CONTROLLER_H
#define TT_METADATA_FINISH_CONTROLLER_H
#include "tt-reader-cancel-io.h"
#include "tt-reader-setup-epoch.h"
#if defined(TT_SHARED_CONTROLLER_IDLE) && !defined(TT_DEFINE_CONTROLLER_IDLE)
int tt_metadata_finish_controller_idle(const struct tt_cancel_io *,void *,const struct tt_setup_epoch *,uint32_t,int,uint32_t,int);
#else
#if defined(TT_DEFINE_CONTROLLER_IDLE)
int
#else
static inline int
#endif
tt_metadata_finish_controller_idle(const struct tt_cancel_io *io,
        void *context,const struct tt_setup_epoch *epoch,uint32_t expected_epoch,
        int producers_excluded,uint32_t stock_writers,int cancellation_active) {
    if(!io || !io->read32 || !epoch || expected_epoch<2 || expected_epoch==UINT32_MAX ||
       epoch->current!=expected_epoch || producers_excluded!=1 || stock_writers ||
       cancellation_active) return 0;
    if(io->read32(context,0x400061ac)&1u)return 0;
    uint32_t busy=io->read32(context,0x400061b0);
    busy|=io->read32(context,0x400061b4);
    busy|=io->read32(context,0x400061b8);
    busy|=io->read32(context,0x400061bc);
    if(busy&0x10001u)return 0;
    /* Bracket with SETUP: a newly arriving request must retain ownership for
     * explicit cancellation instead of authorizing successful cleanup. */
    return !(io->read32(context,0x400061ac)&1u) && epoch->current==expected_epoch;
}
#endif
#endif
