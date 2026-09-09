/* Atomic cancellation retirement plus private-storage reuse. Caller retains
 * one common guard throughout, and independently proves quiescence. No MMIO.
 * Never invoke a separate retire first: identity checks must precede release.
 * Inputs are trusted nonaliasing lifecycle objects, not host pointers.
 */
#ifndef TT_METADATA_CANCEL_FINISH_H
#define TT_METADATA_CANCEL_FINISH_H
#include "tt-metadata-cancel-retire.h"
/* Volatile byte stores keep freestanding builds independent of compiler
 * runtime memset/memclr helpers. The caller's guard covers the whole clear. */
static inline void tt_metadata_cancel_clear(void *record,unsigned size) {
    volatile unsigned char *bytes=(volatile unsigned char *)record;
    for(unsigned i=0;i<size;++i) bytes[i]=0;
}
static inline int tt_metadata_cancel_finish(uintptr_t context,uint32_t status,
        uint32_t event_serial,uint32_t event_epoch,
        const struct tt_metadata_publication *pub,
        struct tt_metadata_prime_observer *observer,
        struct tt_submission_state *sub,struct tt_reader_events *events,
        struct tt_completion_bindings *binding,struct tt_owned_flush *attempt,
        struct tt_metadata_completion_status *original,
        uint32_t current_epoch,int independently_quiescent) {
    if(!attempt || !observer || !original) return 0;
    /* Missing capture is valid on cancellation. A nonempty record must belong
     * to this attempt, otherwise retain it and the submission for diagnosis. */
    if((original->owner.serial || original->owner.epoch || original->original) &&
        (original->owner.serial!=attempt->owner.serial ||
         original->owner.epoch!=attempt->owner.epoch)) return 0;
    if(!tt_metadata_cancel_retire(context,status,event_serial,event_epoch,pub,observer,
        sub,events,binding,attempt,current_epoch,independently_quiescent)) return 0;
    tt_metadata_cancel_clear(attempt,sizeof(*attempt));
    tt_metadata_cancel_clear(observer,sizeof(*observer));
    tt_metadata_cancel_clear(original,sizeof(*original));
    /* Deliberately preserve publication generation, global serial counters,
     * queued events, other direction's owner/binding and all failure flags. */
    return 1;
}
#endif
