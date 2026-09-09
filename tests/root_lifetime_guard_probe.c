/* Offline-only entry guard. No installed hook, allocation, or epoch-reopen API.
 * Requires privileged execution and serialization of all custom read operations
 * using the same interrupt exclusion; NMI/HardFault producers are not covered.
 */
#include "tt-read-policy-lifetime.h"

struct tt_root_probe_state {
    struct tt_read_lifecycle read;
    uint32_t count;
    struct tt_scalar_read_binding policy[16];
};
__attribute__((section(".root_state")))
struct tt_root_probe_state tt_root_probe_state = {0};

extern int tt_probe_stock_root_init(int argument);

void tt_probe_policy_revoke(void) {
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n\tcpsid i" : "=r"(mask) :: "memory");
    tt_read_policy_revoke(&tt_root_probe_state.read, tt_root_probe_state.policy,
                          &tt_root_probe_state.count);
    __asm__ volatile("dmb\n\tmsr primask, %0" :: "r"(mask) : "memory");
}

int tt_probe_guarded_root_init(int argument) {
    tt_probe_policy_revoke();
    /* Deliberately no re-enable, including success or an invalid argument:
     * neither proves fresh peer bindings or excludes an old reply. */
    return tt_probe_stock_root_init(argument);
}
