#include <assert.h>
#include <string.h>
#include "tt-read-submit.h"
static unsigned barriers;
static void barrier(void) { ++barriers; }
int main(void) {
    struct tt_read_lifecycle read = {0};
    struct tt_frame_admission owner = {0};
    uint32_t meta[8] = {0x10008a0c,512,0,0,0,0,0,0};
    uint8_t storage[512] = {0};
    /* Synthetic frame: tests transport/lifecycle, not a real DSP command. */
    uint8_t frame[16] = {0,0,0,0,1,0,0,0x80};
    assert(tt_read_prepare(&read, 0x80000001u, 100, 20));
    owner.stock_active = 1;
    assert(tt_read_submit_prepared(&read,&owner,101,1,meta,storage,frame,barrier)==0);
    assert(read.phase == TT_READ_PREPARED && meta[7] == 0 && barriers == 0);
    owner.stock_active = 0;
    frame[4] = 2;
    assert(tt_read_submit_prepared(&read,&owner,102,1,meta,storage,frame,barrier)==-2);
    assert(read.phase == TT_READ_PREPARED && meta[7] == 0);
    frame[4] = 1;
    assert(tt_read_submit_prepared(&read,&owner,103,1,meta,storage,frame,barrier)==16);
    assert(read.phase == TT_READ_INFLIGHT && meta[7] == 16 && barriers == 1);
    assert(!memcmp(storage, frame, 16));
    /* A repeated host operation cannot enqueue the same prepared ID again. */
    assert(tt_read_submit_prepared(&read,&owner,104,1,0,0,0,0)==-2);
    assert(meta[7] == 16 && barriers == 1);
    assert(tt_read_reply(&read,104,0x80000001u,0,42));
    assert(read.phase == TT_READ_COMPLETE && read.value_bits == 42);
    assert(tt_read_prepare(&read,0x80000002u,110,10));
    assert(tt_read_submit_prepared(&read,&owner,120,1,0,0,0,0)==-2);
    assert(read.phase == TT_READ_EXPIRED && meta[7] == 16);
    assert(tt_read_prepare(&read,0x80000003u,121,10));
    assert(tt_read_submit_prepared(&read,&owner,121,0,0,0,0,0)==-2);
    assert(read.phase == TT_READ_DISCONNECTED && read.high_water_id == 0x80000003u);
    /* Separate fresh test fixture, NOT a runtime reconnect/reset recipe. */
    read = (struct tt_read_lifecycle){0};
    assert(tt_read_prepare(&read,0x80000001u,0,10));
    meta[1] = 1;
    assert(tt_read_submit_prepared(&read,&owner,1,1,meta,storage,frame,barrier)==-1);
    assert(read.phase == TT_READ_SEND_FAILED && owner.poisoned);
    assert(read.high_water_id == 0x80000001u && meta[7] == 16 && barriers == 1);
    return 0;
}
