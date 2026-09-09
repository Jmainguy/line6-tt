/* Offline orchestration only. Requires the same privilege/NMI assumptions
 * as the reader and intact stock queue/task-list invariants. Stock scheduling
 * can pend a context switch; this is not a measured wall-clock USB bound.
 */
#include "tt-reader-critical.h"
#include "tt-read-submit.h"
#ifdef TT_SESSION_CORE
extern int tt_probe_policy_submit(const uint8_t *envelope, uint32_t length);
#else
extern int tt_probe_policy_submit(void);
#endif
extern void tt_probe_policy_revoke(void);
extern void tt_stock_reader_kick(uintptr_t stream, uint32_t force_threshold);

#ifdef TT_SESSION_CORE
int tt_probe_submit_and_kick(const uint8_t *envelope, uint32_t length) {
    int result = tt_probe_policy_submit(envelope,length);
#else
int tt_probe_submit_and_kick(void) {
    int result = tt_probe_policy_submit();
#endif
    if (result != TT_SUBMIT_PUBLISHED) return result;
    /* Submission's mask has been restored. Exclude teardown/worker updates
     * during the separate scheduling transaction, rechecking fixed binding.
     */
    uint32_t mask = tt_reader_enter();
    if (*(const volatile uint32_t *)(uintptr_t)0x10003f74u == 0x10003f7cu &&
        *(const volatile uint32_t *)(uintptr_t)0x10004138u == 3u) {
        tt_stock_reader_kick(0x10003f7cu, 0);
    } else {
        tt_probe_policy_revoke();
    }
    tt_reader_leave(mask);
    /* Bytes already escaped to the ring: never advertise retryable failure.
     * If the second check failed, the result poll reports DISCONNECTED.
     */
    return TT_SUBMIT_PUBLISHED;
}
