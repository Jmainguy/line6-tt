/* Isolated ARM size/ABI probe; NOT a task/IRQ admission adapter.
 * Caller must hold the common guard and provide private valid token storage.
 * Quiescence input must come from proven lifecycle checks, not QUIET alone.
 * Direct MMIO callback has no bus-fault recovery. Never invoke this probe
 * from an unverified context. No stock hook references these entry points.
 */
#include "tt-reader-submission.h"
#include "tt-reader-submission-observe.h"
extern volatile const uint32_t tt_submission_epoch;
struct tt_submission_state tt_probe_submissions
    __attribute__((section(".submission_state")))={0};
int tt_probe_submission_reserve(unsigned d,uint32_t epoch,int quiet,
        struct tt_submission_token *out) {
    return tt_submission_reserve(&tt_probe_submissions,d,epoch,quiet,out);
}
int tt_probe_submission_arm(unsigned d,struct tt_submission_token token) {
    return tt_submission_arm(&tt_probe_submissions,d,token,tt_submission_epoch);
}
int tt_probe_submission_complete(unsigned d,struct tt_submission_token *out) {
    return tt_submission_complete(&tt_probe_submissions,d,out);
}
int tt_probe_submission_release(unsigned d,struct tt_submission_token token,int quiet) {
    return tt_submission_release(&tt_probe_submissions,d,token,quiet);
}
static int read32(void *unused,uintptr_t address,uint32_t *value) {
    (void)unused;
    __asm__ volatile("dmb sy":::"memory");
    *value=*(volatile const uint32_t *)address;
    __asm__ volatile("dmb sy":::"memory");
    return 1;
}
static uint32_t epoch(void *unused) { (void)unused; return tt_submission_epoch; }
static const struct tt_submission_observe_ops ops={read32,epoch};
enum tt_submission_observation tt_probe_submission_observe(unsigned d,uint32_t expected) {
    return tt_submission_observe(d,expected,&ops,0);
}
