/* Offline fixed-access callbacks. No bus-fault recovery, DMA ownership proof,
 * or live installation. Caller must be the admitted privileged USB task.
 * PRIMASK/context checks are necessary, not sufficient, authority checks. */
#include "../firmware/tt-metadata-transmit.h"
static int admitted(void *context) {
    uint32_t mask;
    __asm__ volatile("mrs %0, primask":"=r"(mask)::"memory");
    return (uintptr_t)context==TT_USB_CONTEXT && mask==1;
}
uint32_t tt_metadata_io_read(void *context,uintptr_t address) {
    if(!admitted(context)) return UINT32_MAX;
    switch(address) {
        case 0x400061ac: case 0x400061b0: case 0x400061b4:
        case 0x400061b8: case 0x400061bc:
        case TT_USB_CONTEXT+0x148: case TT_USB_CONTEXT+0x14c:
        case 0x2000c84c: break;
        default:return UINT32_MAX;
    }
    __asm__ volatile("dmb sy":::"memory");
    uint32_t result=*(volatile const uint32_t *)address;
    __asm__ volatile("dmb sy":::"memory");
    return result;
}
int tt_metadata_io_write(void *context,uintptr_t address,uint32_t value) {
    if(!admitted(context)) return 0;
    switch(address) {
        case 0x2000d020: if(value!=1) return 0;break;
        case 0x2000d024: if(value!=0x148080) return 0;break;
        case 0x2000d028: if(value!=TT_USB_EP0_IN_BUFFER) return 0;break;
        case 0x2000d02c: case 0x2000d030: case 0x2000d034: case 0x2000d038:
            if(value!=0x10006000) return 0;break;
        case 0x2000d03c: if(value) return 0;break;
        case 0x2000c848: if(value!=0x2000d020) return 0;break;
        case 0x2000c84c: if(value&0xc0) return 0;break;
        case 0x400061b0: if(value!=0x10000) return 0;break;
        default:return 0;
    }
    __asm__ volatile("dmb sy":::"memory");
    *(volatile uint32_t *)address=value;
    __asm__ volatile("dsb sy":::"memory");
    return 1; /* issued store, not acknowledgement or completion */
}
uint32_t tt_metadata_io_now(void *context) {
    if(!admitted(context)) return UINT32_MAX;
    return *(volatile const uint32_t *)(uintptr_t)0x10000008;
}
void tt_metadata_io_barrier(void *context) {
    (void)context;
    __asm__ volatile("dmb sy":::"memory");
}
const struct tt_metadata_transmit_io tt_metadata_fixed_io={
    {tt_metadata_io_read,tt_metadata_io_write,tt_metadata_io_now},tt_metadata_io_barrier};
