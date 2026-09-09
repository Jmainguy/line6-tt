#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "tt-property-read-frame.h"
int main(void) {
    /* Synthetic policy, NOT an approved TT object/property binding. */
    struct tt_scalar_read_binding policy[2] = {{0x1234,0x251,1},{42,43,0}};
    uint8_t out[16], old[16];
    memset(out,0xa5,16); memcpy(old,out,16);
    assert(!tt_property_read_frame(out,0x80000001u,0,0,0));
    assert(!tt_property_read_frame(out,0x80000001u,policy,0,0));
    assert(!tt_property_read_frame(out,0x80000001u,policy,17,0));
    assert(!tt_property_read_frame(out,0x80000001u,policy,2,2));
    assert(!tt_property_read_frame(out,0x80000001u,policy,2,UINT32_MAX));
    assert(!tt_property_read_frame(out,0x80000001u,policy,2,1));
    for (unsigned i = 0; i < 4; ++i) {
        uint32_t ids[] = {0,1,0x7fffffffu,UINT32_MAX};
        assert(!tt_property_read_frame(out,ids[i],policy,2,0));
    }
    assert(!memcmp(old,out,16));
    assert(tt_property_read_frame(out,0x80000001u,policy,2,0));
    const uint8_t expected[16] = {2,0,0,8,1,0,0,0x80,0x34,0x12,0,0,0x51,2,0,0};
    assert(!memcmp(out,expected,16));
    assert(fwrite(out,1,16,stdout)==16);
    return 0;
}
