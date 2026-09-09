/* Isolated fit only. Trusted callers supply exclusion and private pointers.
 * No hardware attribution, quiescence proof, task admission or wake here. */
#include "tt-reader-completion.h"
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_reader_events tt_probe_events;
struct tt_completion_bindings tt_probe_bindings
    __attribute__((section(".completion_state")))={0};
int tt_probe_completion_publish(unsigned direction) {
    return tt_completion_publish(&tt_probe_submissions,&tt_probe_events,
                                 &tt_probe_bindings,direction);
}
int tt_probe_completion_resolve(const struct tt_reader_event *event,
        struct tt_submission_token *out) {
    return tt_completion_resolve(&tt_probe_submissions,&tt_probe_events,
                                 &tt_probe_bindings,event,out);
}
int tt_probe_completion_retire(struct tt_reader_event *event,int quiescent) {
    return tt_completion_retire(&tt_probe_submissions,&tt_probe_events,
                                &tt_probe_bindings,event,quiescent);
}
