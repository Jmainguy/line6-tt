#include <assert.h>
#include "tt-flash-metadata-request.h"
static int check(uint32_t s0,uint32_t s1,uint32_t phase) {
    return tt_flash_metadata_request(TT_USB_CONTEXT,s0,s1,phase,
        TT_USB_EP0_IN_BUFFER,TT_USB_CONTEXT+0x124,64,0);
}
int main(void) {
    assert(check(0x2a69c0,20u<<16,1)==TT_FLASH_ADMIT);
    for(unsigned type=0;type<256;type++)
        assert(check(0x2a6900|type,20u<<16,1)==(type==0xc0?1:-1));
    for(unsigned command=0;command<65536;command++)
        assert(check((command<<16)|0x69c0,20u<<16,1)==(command==0x2a?1:0));
    for(unsigned request=0;request<256;request++)
        assert(check(0x2a00c0|(request<<8),20u<<16,1)==(request==0x69?1:0));
    for(unsigned value=0;value<65536;value++) {
        assert(check(0x2a69c0,value<<16,1)==(value==20?1:-1));
        assert(check(0x2a69c0,(20u<<16)|value,1)==(value==0?1:-1));
    }
    for(unsigned phase=0;phase<256;phase++)
        assert(check(0x2a69c0,20u<<16,phase)==(phase==1?1:-1));
    uintptr_t expected[3]={TT_USB_CONTEXT,TT_USB_EP0_IN_BUFFER,TT_USB_CONTEXT+0x124};
    for(unsigned field=0;field<3;field++) for(unsigned bit=0;bit<32;bit++) {
        uintptr_t values[3]={expected[0],expected[1],expected[2]};
        values[field]^=(uintptr_t)1u<<bit;
        assert(tt_flash_metadata_request(values[0],0x2a69c0,20u<<16,1,
            values[1],values[2],64,0)==TT_FLASH_REJECT);
    }
    for(unsigned n=0;n<128;n++) {
        assert(tt_flash_metadata_request(expected[0],0x2a69c0,20u<<16,1,
            expected[1],expected[2],n,0)==(n>=20?1:-1));
        assert(tt_flash_metadata_request(expected[0],0x2a69c0,20u<<16,1,
            expected[1],expected[2],64,n)==(n==0?1:-1));
    }
    assert(check(0x2a6840,20u<<16,1)==TT_FLASH_OTHER); /* stock updater */
    return 0;
}
