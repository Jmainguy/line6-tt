/* Offline adapter; output is an internal trusted pointer, never USB input. */
#include "tt-reader-critical.h"
#include "tt-read-snapshot.h"
extern struct tt_read_lifecycle tt_probe_state;
int tt_probe_result(uint32_t id, struct tt_read_result *out) {
    uint32_t mask = tt_reader_enter();
    int result = tt_read_snapshot(&tt_probe_state,tt_reader_now(),id,out);
    tt_reader_leave(mask);
    return result;
}
