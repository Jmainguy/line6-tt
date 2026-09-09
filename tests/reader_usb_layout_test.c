#include <assert.h>
#include "tt-reader-usb-layout.h"
int main(void) {
    uintptr_t expected[]={TT_USB_CONTEXT,TT_USB_DTD_BASE,TT_USB_QH_BASE,TT_USB_EP0_OUT_BUFFER};
    assert(TT_USB_EP0_OUT_BUFFER==0x100059eeu);
    assert(tt_reader_usb_layout_matches(expected[0],expected[1],expected[2],expected[3]));
    for(unsigned field=0;field<4;++field) for(unsigned bit=0;bit<32;++bit) {
        uintptr_t altered[4];
        for(unsigned i=0;i<4;++i) altered[i]=expected[i];
        altered[field]^=(uintptr_t)1<<bit;
        assert(!tt_reader_usb_layout_matches(altered[0],altered[1],altered[2],altered[3]));
    }
    for(uint32_t phase=1;phase<=2;++phase) {
        uintptr_t p[]={TT_USB_CONTEXT,phase==1?TT_USB_EP0_IN_BUFFER:TT_USB_EP0_OUT_BUFFER,
                       TT_USB_CONTEXT+(phase==1?0x124u:0x11cu)};
        assert(tt_reader_usb_callback_matches(p[0],phase,p[1],p[2]));
        for(unsigned field=0;field<3;++field) for(unsigned bit=0;bit<sizeof(uintptr_t)*8;++bit) {
            uintptr_t q[]={p[0],p[1],p[2]}; q[field]^=(uintptr_t)1<<bit;
            assert(!tt_reader_usb_callback_matches(q[0],phase,q[1],q[2]));
        }
        for(uint32_t other=0;other<8;++other) if(other!=phase)
            assert(!tt_reader_usb_callback_matches(p[0],other,p[1],p[2]));
        assert(!tt_reader_usb_callback_matches(p[0],UINT32_MAX,p[1],p[2]));
    }
}
