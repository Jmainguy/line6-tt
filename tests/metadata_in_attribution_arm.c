/* Conditional IN attribution adapter for the original-status IRQ route.
 * CUSTOM must originate from the exclusive takeover/drain/prime lifecycle;
 * every descriptor/PRIME writer must honor that lease. These comparisons
 * cannot establish that global invariant. Not installation authorization.
 * State is linker-bound, not tied to a historical AHB layout.
 */
#include "../firmware/tt-metadata-takeover.h"
#include "../firmware/tt-metadata-prime-observer.h"
#include "../firmware/tt-metadata-publication.h"
extern struct tt_metadata_takeover tt_metadata_takeover_state;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_metadata_prime_observer tt_metadata_observer_state;
extern struct tt_metadata_publication tt_metadata_publication_state;
extern volatile uint32_t tt_stock_ep0_writers;

__attribute__((section(".in_attribution")))
int tt_status_attribution_provider(uint32_t original,uint32_t *serial,uint32_t *epoch) {
    /* Status errors still require identity-preserving cancellation. Do not
     * reject them as though no completion occurred. Outputs are trusted IRQ
     * stack locations supplied by metadata_status_capture_route.S, not USB. */
    (void)original;
    uint32_t mask,ipsr,control;
    __asm__ volatile("mrs %0,primask\n mrs %1,ipsr\n mrs %2,control"
        :"=r"(mask),"=r"(ipsr),"=r"(control)::"memory");
    if(mask!=1 || (!ipsr && (control&1u)) || !serial || !epoch ||
       serial==epoch || tt_stock_ep0_writers ||
       tt_metadata_takeover_state.phase!=TT_TAKEOVER_CUSTOM) return 0;
    /* The shared validator latches failure on corruption. Validate a private
     * snapshot here: this attribution-only adapter must not mutate ownership. */
    struct tt_submission_state snapshot;
    volatile unsigned char *dst=(volatile unsigned char *)&snapshot;
    const volatile unsigned char *src=(const volatile unsigned char *)&tt_probe_submissions;
    for(unsigned i=0;i<sizeof(snapshot);++i) dst[i]=src[i];
    if(!tt_submission_valid(&snapshot)) return 0;
    const struct tt_submission_slot *slot=&tt_probe_submissions.slot[1];
    const struct tt_metadata_prime_observer *observer=&tt_metadata_observer_state;
    if(slot->phase!=TT_SUBMISSION_ARMED ||
       tt_metadata_takeover_state.epoch!=slot->token.epoch ||
       tt_metadata_publication_state.generation!=slot->token.epoch ||
       tt_metadata_publication_state.armed ||
       observer->owner.serial!=slot->token.serial ||
       observer->owner.epoch!=slot->token.epoch ||
       !observer->timeout || observer->timeout>=0x80000000u ||
       (unsigned)observer->result>TT_META_PRIME_COMPLETION) return 0;
    __asm__ volatile("dmb sy":::"memory");
    /* Fixed context bases only. Hardware may advance the QH overlay; never
     * use its current/next fields as a stable software submission identity. */
    if(*(volatile const uint32_t *)(uintptr_t)0x10005b0c!=0x2000d000u ||
       *(volatile const uint32_t *)(uintptr_t)0x10005b10!=0x2000c800u) return 0;
    *serial=slot->token.serial;
    *epoch=slot->token.epoch;
    return 1;
}
