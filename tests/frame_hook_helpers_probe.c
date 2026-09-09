/* Offline ARM helper implementation. Not part of production build.
 * Requires privileged execution and no NMI/HardFault producer. These
 * assumptions, startup epoch and installed caller stack remain unproved.
 */
#include "tt-frame-instance.h"
/* Explicit initialized section: do not rely on stock BSS clearing this tail. */
__attribute__((section(".frame_state")))
struct tt_frame_admission tt_probe_frame_state = {0};

static inline uint32_t irq_save(void) {
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n\tcpsid i" : "=r"(mask) :: "memory");
    return mask;
}
static inline void irq_restore(uint32_t mask) {
    __asm__ volatile("dmb\n\tmsr primask, %0" :: "r"(mask) : "memory");
}
uint32_t tt_probe_hook_enter(uintptr_t proxy) {
    uint32_t mask = irq_save();
    uint32_t ticket = tt_frame_instance_enter(&tt_probe_frame_state, proxy);
    irq_restore(mask);
    return ticket;
}
void tt_probe_hook_exit(uint32_t ticket, int32_t result) {
    uint32_t mask = irq_save();
    tt_frame_instance_exit(&tt_probe_frame_state, ticket, result);
    irq_restore(mask);
}
