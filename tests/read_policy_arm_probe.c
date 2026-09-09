/* Offline combined fit probe. No live policy entries or USB dispatch binding.
 * All entry points require the externally proven serialized context.
 */
#include "tt-read-policy-lifetime.h"
#include "tt-read-submit.h"
#ifdef TT_SERIALIZED_READER
#include "tt-reader-critical.h"
#include "tt-read-prepare-policy.h"
#include "tt-read-host-transaction.h"
#endif
#ifdef TT_SESSION_CORE
#include "tt-reader-session-transaction.h"
#ifdef TT_INITIAL_PRIORITY_POLICY
#include "tt-priority-control-policy.h"
#endif
__attribute__((section(".reader_session")))
static struct tt_reader_session tt_probe_session = {0};
#endif
extern struct tt_read_lifecycle tt_probe_state;
extern struct tt_frame_admission tt_probe_frame_state;
/* Full bounded policy capacity; zero count denies all reads at startup. */
__attribute__((section(".policy_state")))
struct tt_scalar_read_binding tt_probe_policy[16] = {{0}};
__attribute__((section(".policy_state")))
uint32_t tt_probe_policy_count = 0;
#ifdef TT_SERIALIZED_READER
/* Persistent owner-only frame, never a USB-supplied pointer or borrowed stack.
 * Non-secret bytes may remain after revocation; lifecycle denies publication.
 */
__attribute__((section(".prepared_frame")))
static uint8_t tt_probe_prepared_frame[16] = {0};
__attribute__((section(".host_transaction")))
static struct tt_host_read_transaction tt_probe_transaction = {0};
#endif

#if defined(TT_SESSION_CORE) && defined(TT_INITIAL_PRIORITY_POLICY)
extern int tt_stock_service_init(void);
#ifdef TT_PRIORITY_POLICY_LIFECYCLE
#define TT_PRIORITY_POLICY_SECTION __attribute__((section(".root_policy_lifecycle_entry")))
#elif defined(TT_PRIORITY_POLICY_NEAR)
#define TT_PRIORITY_POLICY_SECTION __attribute__((section(".root_policy_activation")))
#else
#define TT_PRIORITY_POLICY_SECTION
#endif
/* Replacement target for the single stock BL at 0x10086a82. It preserves the
 * stock return exactly. Only a complete successful initializer can attempt
 * initial publication; every validation read and publication is masked with
 * the same reader exclusion. No used or closed session can be re-opened.
 */
TT_PRIORITY_POLICY_SECTION int tt_probe_service_init_and_policy(void) {
    int result = tt_stock_service_init();
    if (result < 0) return result;
    uint32_t mask = tt_reader_enter();
    const volatile uint32_t *context_root = (const volatile uint32_t *)0x100041b0u;
    const volatile uint32_t *service = (const volatile uint32_t *)0x100162c4u;
    uint32_t root = *context_root;
    uint32_t service_root = service[1];
    uint32_t descriptor_pointer = service[2];
    uint32_t descriptor_count = service[4];
    uint32_t parent = root ? *(const volatile uint32_t *)(uintptr_t)(root+8) : 1;
    uint32_t marker = root ? *(const volatile uint32_t *)(uintptr_t)(root+12) : 0;
    uint32_t peer = root ? *(const volatile uint32_t *)(uintptr_t)(root+4) : 0;
    const struct tt_runtime_property_descriptor *descriptors =
        (const struct tt_runtime_property_descriptor *)(uintptr_t)0x10006940u;
    (void)tt_priority_control_policy_activate_initial(tt_probe_policy,
        &tt_probe_policy_count,&tt_probe_session,&tt_probe_state,
        &tt_probe_transaction,root,service_root,parent,marker,peer,
        descriptor_pointer,descriptors,descriptor_count);
    tt_reader_leave(mask);
    return result;
}
#undef TT_PRIORITY_POLICY_SECTION
#endif

static void barrier(void) { __asm__ volatile("dmb" ::: "memory"); }

#ifdef TT_SERIALIZED_READER
#ifdef TT_SESSION_CORE
int tt_probe_session_open(const uint8_t *cookie, uint32_t length) {
    uint32_t mask = tt_reader_enter();
    int result = cookie && length==16 && tt_session_open(&tt_probe_session,cookie);
    tt_reader_leave(mask);
    return result;
}
int tt_probe_session_status(uint8_t *out) {
    uint32_t mask = tt_reader_enter();
    int result = tt_session_status_encode(&tt_probe_session,out);
    tt_reader_leave(mask);
    return result;
}
/* Trusted output buffers: 36 disjoint bytes owned by the future dispatcher.
 * No borrowed state or snapshot pointer escapes the guarded interval.
 */
int tt_probe_session_receipt(uint8_t *out) {
    uint32_t mask = tt_reader_enter();
    int result = tt_session_receipt_encode(&tt_probe_session,out,&tt_probe_transaction);
    tt_reader_leave(mask);
    return result;
}
int tt_probe_session_result(uint32_t id, uint8_t *out) {
    uint32_t mask = tt_reader_enter();
    struct tt_read_result snapshot;
    int result = out && tt_probe_session.phase == TT_SESSION_BOUND &&
        tt_read_snapshot(&tt_probe_state,tt_reader_now(),id,&snapshot) &&
        tt_session_result_encode(&tt_probe_session,out,&snapshot);
    tt_reader_leave(mask);
    return result;
}
int tt_probe_session_latest_result(uint8_t *out) {
    /* Keep journal ID lookup and result snapshot in one interval. The nested
     * adapter restores the already-masked value, not unconditional enable.
     */
    uint32_t mask = tt_reader_enter();
    int result = tt_probe_session_result(tt_probe_transaction.request_id,out);
    tt_reader_leave(mask);
    return result;
}
int tt_probe_policy_prepare(const uint8_t *envelope, uint32_t length,
                            uint32_t *internal_id) {
    uint32_t mask = tt_reader_enter();
    int result = tt_session_read_prepare(&tt_probe_session,&tt_probe_transaction,
        &tt_probe_state,tt_probe_prepared_frame,envelope,length,tt_reader_now(),
        tt_probe_policy,tt_probe_policy_count,internal_id);
    tt_reader_leave(mask);
    return result;
}
#else
int tt_probe_policy_prepare(uint32_t token, uint32_t timeout, uint32_t selector,
                            uint32_t *internal_id) {
    uint32_t mask = tt_reader_enter();
    int result = tt_host_read_prepare(&tt_probe_transaction,&tt_probe_state,
        tt_probe_prepared_frame,token,selector,timeout,tt_reader_now(),
        tt_probe_policy,tt_probe_policy_count,internal_id);
    tt_reader_leave(mask);
    return result;
}
#endif
#else
int tt_probe_policy_encode(uint8_t out[16], uint32_t id, uint32_t selector) {
    return tt_property_read_frame(out,id,tt_probe_policy,tt_probe_policy_count,selector);
}
#endif
void tt_probe_policy_revoke(void) {
#ifdef TT_SERIALIZED_READER
    uint32_t mask = tt_reader_enter();
#endif
#ifdef TT_SESSION_CORE
    tt_session_read_close(&tt_probe_session,&tt_probe_state,tt_probe_policy,
                          &tt_probe_policy_count);
#else
    tt_read_policy_revoke(&tt_probe_state,tt_probe_policy,&tt_probe_policy_count);
#endif
#ifdef TT_SERIALIZED_READER
    tt_reader_leave(mask);
#endif
}
#ifdef TT_SERIALIZED_READER
#ifdef TT_SESSION_CORE
int tt_probe_policy_submit(const uint8_t *envelope, uint32_t length) {
#else
int tt_probe_policy_submit(void) {
#endif
    uint32_t mask = tt_reader_enter();
    uint32_t now = tt_reader_now();
    /* Fixed DSP instance only. Read readiness, never follow the binding as a
     * pointer. This snapshot does not establish a new epoch after rebind.
     */
    uint32_t binding = *(const volatile uint32_t *)(uintptr_t)0x10003f74u;
    int live = binding == 0x10003f7cu &&
        *(const volatile uint32_t *)(uintptr_t)0x10004138u == 3u;
    volatile uint32_t *meta = (volatile uint32_t *)(uintptr_t)0x10003fccu;
    volatile uint8_t *storage = (volatile uint8_t *)(uintptr_t)0x10008a0cu;
    const uint8_t *frame = tt_probe_prepared_frame;
#else
int tt_probe_policy_submit(uint32_t now, int live, volatile uint32_t meta[8],
                            volatile uint8_t storage[512], const uint8_t frame[16]) {
#endif
#ifdef TT_SESSION_CORE
    int result = tt_session_read_submit(&tt_probe_session,&tt_probe_state,
        &tt_probe_frame_state,envelope,length,now,live,meta,storage,frame,barrier);
#else
    int result = tt_read_submit_prepared(&tt_probe_state,&tt_probe_frame_state,
                                    now,live,meta,storage,frame,barrier);
#endif
#ifdef TT_SERIALIZED_READER
    tt_reader_leave(mask);
#endif
    /* Caller must kick only AFTER this function has restored the mask. */
    return result;
}
