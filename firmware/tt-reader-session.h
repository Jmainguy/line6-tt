/* Offline accidental-replay isolation, NOT authentication. Serialized caller;
 * cookie is a fresh host-generated nonzero 128-bit value. No open retries
 * after ambiguous USB failure/reset; query binding instead. No runtime reset.
 */
#ifndef TT_READER_SESSION_H
#define TT_READER_SESSION_H
#include <stdint.h>
enum tt_session_phase { TT_SESSION_UNBOUND, TT_SESSION_BOUND, TT_SESSION_CLOSED };
struct tt_reader_session { uint32_t phase; uint8_t cookie[16]; };
static inline int tt_session_matches(const struct tt_reader_session *s,
                                    const uint8_t cookie[16]) {
    if (s->phase != TT_SESSION_BOUND) return 0;
    unsigned difference=0;
    for(unsigned i=0;i<16;++i) difference |= s->cookie[i]^cookie[i];
    return difference==0;
}
/* OPEN is once per boot, including identical cookies. Lost acknowledgement
 * must be resolved by a read of the existing binding, never another OPEN.
 * Host must discard its cookie when it sees unbound/closed/disconnected state.
 */
static inline int tt_session_open(struct tt_reader_session *s,
                                 const uint8_t cookie[16]) {
    if (s->phase != TT_SESSION_UNBOUND) return 0;
    unsigned nonzero=0;
    for(unsigned i=0;i<16;++i) nonzero |= cookie[i];
    if (!nonzero) return 0;
    for(unsigned i=0;i<16;++i) s->cookie[i]=cookie[i];
    s->phase=TT_SESSION_BOUND;
    return 1;
}
/* Does not reset diagnostic IDs, journal or policy; caller must revoke those
 * in the SAME serialized interval. Keep the cookie for failure diagnostics.
 */
static inline void tt_session_close(struct tt_reader_session *s) {
    s->phase=TT_SESSION_CLOSED;
}
#endif
