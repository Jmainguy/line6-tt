/* Offline ARM adapter primitives. Privileged thread/IRQ execution only;
 * NMI/HardFault must not access reader state. Not an installed API.
 * Counter units are raw stock ticks, with cadence/reset gates still open.
 */
#ifndef TT_READER_CRITICAL_H
#define TT_READER_CRITICAL_H
#include <stdint.h>
static inline uint32_t tt_reader_enter(void) {
    uint32_t saved;
    __asm__ volatile("mrs %0, primask\n\tcpsid i" : "=r"(saved) :: "memory");
    return saved;
}
static inline uint32_t tt_reader_now(void) {
    return *(const volatile uint32_t *)(uintptr_t)0x10000008u;
}
static inline void tt_reader_leave(uint32_t saved) {
    __asm__ volatile("dmb\n\tmsr primask, %0" :: "r"(saved) : "memory");
}
#endif
