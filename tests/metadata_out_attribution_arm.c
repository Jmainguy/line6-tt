/* Attribution consistency checks, conditional on exclusive producer wiring.
 * CUSTOM must only come from the validated takeover/OUT-prime lifecycle;
 * all descriptor writers must honor that lease. These reads cannot prove
 * that global invariant by themselves. Not installation authorization.
 * Software ownership records are linker-bound so the same object works in
 * historical and retained layouts. Hardware addresses remain fixed and the
 * controller's descriptor pointers are never followed. */
#include "../firmware/tt-metadata-out-dispatch.h"
#define AT(t,a) ((t *)(uintptr_t)(a))
extern struct tt_metadata_takeover tt_metadata_takeover_state;
extern struct tt_submission_token tt_metadata_out_owner;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_metadata_prime_observer tt_metadata_out_observer;
extern volatile uint32_t tt_stock_ep0_writers;
__attribute__((section(".out_attribution_entry")))
int tt_out_irq_attribution(uint32_t serial,uint32_t epoch) {
    uint32_t mask,ipsr,control;
    __asm__ volatile("mrs %0,primask\n mrs %1,ipsr\n mrs %2,control"
        :"=r"(mask),"=r"(ipsr),"=r"(control)::"memory");
    if(mask!=1 || !serial || serial==UINT32_MAX || epoch<2 ||
       epoch==UINT32_MAX)return 0;
    if(!ipsr && (control&1))return 0;
    const struct tt_metadata_takeover *lease=&tt_metadata_takeover_state;
    const struct tt_submission_token *saved=&tt_metadata_out_owner;
    const struct tt_submission_state *sub=&tt_probe_submissions;
    const struct tt_metadata_prime_observer *observer=&tt_metadata_out_observer;
    if(lease->phase!=TT_TAKEOVER_CUSTOM || lease->epoch!=epoch ||
       tt_stock_ep0_writers || sub->failed ||
       saved->serial!=serial || saved->epoch!=epoch || sub->slot[0].phase!=TT_SUBMISSION_ARMED ||
       sub->slot[0].token.serial!=serial || sub->slot[0].token.epoch!=epoch ||
       observer->owner.serial!=serial || observer->owner.epoch!=epoch ||
       !observer->timeout || observer->timeout>=0x80000000u ||
       (unsigned)observer->result>TT_META_PRIME_COMPLETION)return 0;
    __asm__ volatile("dmb sy":::"memory");
    /* Bases must still identify the one descriptor the owned OUT builder
     * programmed. Do not equate queue-head current/next with a stable identity:
     * hardware advances its overlay. Original completion status is captured
     * separately, including errors, rather than required successful here. */
    return *AT(volatile const uint32_t,0x100059c4+0x148)==0x2000d000 &&
           *AT(volatile const uint32_t,0x100059c4+0x14c)==0x2000c800;
}
