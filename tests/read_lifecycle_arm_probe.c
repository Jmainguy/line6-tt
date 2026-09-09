/* Compile-only size probe. Not part of the installed firmware build.
 * Standalone wrappers deliberately retain every lifecycle operation; final
 * linked costs will depend on adapter callsites, inlining and placement.
 */
#include "tt-read-lifecycle.h"

struct tt_read_lifecycle tt_probe_state;
_Static_assert(sizeof(tt_probe_state) == 28, "update placement audit");

int tt_probe_prepare(uint32_t id, uint32_t now, uint32_t timeout) {
    return tt_read_prepare(&tt_probe_state, id, now, timeout);
}
int tt_probe_admitted(uint32_t now, uint32_t bytes) {
    return tt_read_admitted(&tt_probe_state, now, bytes);
}
int tt_probe_reply(uint32_t now, uint32_t id, int32_t error, uint32_t value) {
    return tt_read_reply(&tt_probe_state, now, id, error, value);
}
void tt_probe_poll(uint32_t now) { tt_read_poll(&tt_probe_state, now); }
void tt_probe_disconnect(void) { tt_read_disconnect(&tt_probe_state); }
