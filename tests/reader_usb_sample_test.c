#include <assert.h>
#include <string.h>
#include "tt-reader-usb-sample.h"
struct fixture { unsigned reads;uint32_t value[9]; };
static uint32_t read32(void *io,uintptr_t addr) {
    struct fixture *f=io;
    const uintptr_t addresses[]={0x10005b0c,0x10005b10,0x10005adc,
        0x10005af4,0x2000d004,0x400061b0,0x400061b4,0x400061b8,0x400061ac};
    assert(f->reads<9 && addr==addresses[f->reads]);
    return f->value[f->reads++];
}
int main(void) {
    struct fixture good={0,{TT_USB_DTD_BASE,TT_USB_QH_BASE,TT_USB_EP0_OUT_BUFFER,
                            24,0x8000,0,0,0,0}}, f=good;
    struct tt_out_sample out;
    assert(tt_reader_usb_sample(read32,&f,TT_USB_CONTEXT,7,&out));
    assert(f.reads==9 && tt_out_observation_complete(&out.completion,24));
    assert(out.generation==7 && out.descriptor==TT_USB_DTD_BASE && out.buffer==TT_USB_EP0_OUT_BUFFER);
    for(unsigned slot=0;slot<3;++slot) for(unsigned bit=0;bit<32;++bit) {
        f=good;f.value[slot]^=1u<<bit;
        memset(&out,0xa5,sizeof out);
        struct tt_out_sample saved=out;
        assert(!tt_reader_usb_sample(read32,&f,TT_USB_CONTEXT,7,&out));
        assert(f.reads==3 && !memcmp(&out,&saved,sizeof out));
    }
    f=good;
    assert(!tt_reader_usb_sample(read32,&f,TT_USB_CONTEXT+4,7,&out));
    assert(!tt_reader_usb_sample(read32,&f,TT_USB_CONTEXT,0,&out));
    assert(!tt_reader_usb_sample(read32,&f,TT_USB_CONTEXT,UINT32_MAX,&out));
    assert(!tt_reader_usb_sample(0,&f,TT_USB_CONTEXT,7,&out));
    assert(!tt_reader_usb_sample(read32,&f,TT_USB_CONTEXT,7,0));
    assert(f.reads==0);
    /* Other endpoints' activity does not mark EP0 active; setup status is
     * conservatively retained in full rather than silently masking it. */
    f=good; f.value[5]=f.value[6]=f.value[7]=0xfffffffeu;
    assert(tt_reader_usb_sample(read32,&f,TT_USB_CONTEXT,7,&out));
    assert(tt_out_observation_complete(&out.completion,24));
    f=good;f.value[8]=2;
    assert(tt_reader_usb_sample(read32,&f,TT_USB_CONTEXT,7,&out));
    assert(!tt_out_observation_complete(&out.completion,24));
}
