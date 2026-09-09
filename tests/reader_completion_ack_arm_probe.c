/* Internal offline entry only. Caller must prove quiescence/attribution,
 * hold lifecycle exclusion, and arrange the subsequent task wake.
 * No stock acknowledgement hook is replaced by this measurement. */
#include "tt-reader-completion-ack.h"
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_reader_events tt_probe_events;
extern struct tt_completion_bindings tt_probe_bindings;
extern int tt_probe_completion_publish(unsigned);
static int read32(void *context,uintptr_t address,uint32_t *out) {
    (void)context;
    __asm__ volatile("dmb" ::: "memory");
    *out=*(volatile uint32_t *)address;
    return 1;
}
static int write32(void *context,uintptr_t address,uint32_t value) {
    (void)context;
    *(volatile uint32_t *)address=value;
    __asm__ volatile("dsb" ::: "memory");
    return 1;
}
static int publish(struct tt_submission_state *sub,struct tt_reader_events *events,
                   struct tt_completion_bindings *binding,unsigned direction) {
    /* This private callback is used only with the fixed globals below. */
    (void)sub; (void)events; (void)binding;
    return tt_probe_completion_publish(direction);
}
__attribute__((section(".completion_ack")))
int tt_probe_completion_ack(unsigned direction,struct tt_submission_token token,
                            int quiescent) {
    static const struct tt_completion_ack_ops ops={read32,write32,publish};
    return tt_completion_capture_pending(&tt_probe_submissions,&tt_probe_events,
        &tt_probe_bindings,direction,token,quiescent,&ops,0);
}
