/* Offline transfer identity. Initialize once, never reset per request.
 * All calls require common exclusion. Observe SETUP before the stock mailbox,
 * including events it rejects; a task callback alone cannot provide provenance.
 */
#ifndef TT_READER_SETUP_EPOCH_H
#define TT_READER_SETUP_EPOCH_H
#include <stdint.h>
#ifndef TT_SETUP_BOOT_EPOCH
#define TT_SETUP_BOOT_EPOCH 0u
#endif
#if TT_SETUP_BOOT_EPOCH != 0 && TT_SETUP_BOOT_EPOCH != 1
#error "Only legacy zero or reserved boot generation one is supported"
#endif
struct tt_setup_epoch { uint32_t current; };
/* UINT32_MAX is terminal exhaustion, never a usable identity. */
static inline uint32_t tt_setup_observe(struct tt_setup_epoch *s) {
    if (s->current<UINT32_MAX) ++s->current;
    return s->current==UINT32_MAX?0:s->current;
}
static inline int tt_setup_matches(const struct tt_setup_epoch *s,
        uint32_t captured) {
    /* A boot-only event generation is never SETUP capture authority. */
    return captured>TT_SETUP_BOOT_EPOCH && captured!=UINT32_MAX && captured==s->current;
}
/* Reset/disconnect invalidates all prior captures and remains terminal.
 * Reinitialization needs a separately proven complete hardware lifetime reset.
 */
static inline void tt_setup_close(struct tt_setup_epoch *s) {
    s->current=UINT32_MAX;
}
#endif
