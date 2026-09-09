/* Offline helper. All future captures/closures must share this exclusion.
 * NMI/fault handlers must not access the tracker. Loadable variant's copy
 * wrapper reads only USB0 ENDPTSETUPSTAT, never writes a controller register.
 */
#include "tt-reader-setup-epoch.h"
#ifdef TT_SETUP_LOADABLE
static struct tt_setup_epoch epoch __attribute__((section(".setup_epoch")))={TT_SETUP_BOOT_EPOCH};
#else
static struct tt_setup_epoch epoch;
#endif
void tt_probe_setup_observe(void) {
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    (void)tt_setup_observe(&epoch);
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
}
#ifdef TT_SETUP_LOADABLE
#include "tt-reader-captured-dispatch.h"
struct tt_setup_capture tt_probe_capture __attribute__((section(".setup_capture")))={0};
extern uint32_t tt_stock_setup_copy(void *,uint32_t,uint32_t *);
uint32_t tt_probe_setup_copy(void *context,uint32_t endpoint,uint32_t *destination) {
    uint32_t mask,before;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    before=epoch.current;
    tt_probe_capture=(struct tt_setup_capture){0};
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    /* Keep stock's tripwire/polling behavior outside our added guard. */
    uint32_t copied=tt_stock_setup_copy(context,endpoint,destination);
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    if (endpoint==0 && copied==8 &&
        (uintptr_t)destination==(uintptr_t)context+0x128u) {
        volatile const uint32_t *pending=(volatile const uint32_t *)0x400061acu;
        unsigned pending_before=*pending;
        uint32_t word0=((volatile const uint32_t *)destination)[0];
        uint32_t word1=((volatile const uint32_t *)destination)[1];
        unsigned pending_after=*pending;
        tt_setup_capture_commit(&tt_probe_capture,&epoch,before,word0,word1,
                                copied,pending_before,pending_after);
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return copied;
}
extern int tt_probe_reader_dispatch(uint32_t,uint32_t,uint32_t,uint8_t *,
                                     size_t,size_t,uint16_t *);
int tt_probe_reader_dispatch_guarded(uint32_t setup0,uint32_t setup1,
        uint32_t phase,uint8_t *data,size_t received,size_t capacity,uint16_t *actual) {
    uint32_t command=setup0>>16;
    if (((setup0>>8)&255)!=0x69 || command<TT_USB_OPEN || command>TT_USB_RESULT)
        return 0;
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    unsigned pending=*(volatile const uint32_t *)0x400061acu;
    int result=-1;
    if (tt_setup_capture_matches(&tt_probe_capture,&epoch,pending,setup0,setup1))
        result=tt_probe_reader_dispatch(setup0,setup1,phase,data,received,capacity,actual);
    else if (actual) *actual=0;
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return result;
}
#include "tt-reader-usb-sample.h"
#include "tt-reader-task-list.h"
static uint32_t tt_probe_usb_read32(void *unused,uintptr_t address) {
    (void)unused;
    return *(volatile const uint32_t *)address;
}
static int tt_probe_usb_sample(void *unused,struct tt_out_sample *out) {
    (void)unused;
    __asm__ volatile("dmb sy":::"memory");
    int result=tt_reader_usb_sample(tt_probe_usb_read32,0,TT_USB_CONTEXT,epoch.current,out);
    __asm__ volatile("dmb sy":::"memory");
    return result;
}
/* Trusted caller supplies a private 32-byte output buffer. Not a USB API.
 * Admission must revalidate capture after this returns/restores its mask.
 */
int tt_probe_out_snapshot(uint32_t required,uint32_t generation,uint8_t out[32]) {
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int result=tt_reader_out_snapshot(required,generation,TT_USB_DTD_BASE,
        (volatile const uint8_t *)TT_USB_EP0_OUT_BUFFER,tt_probe_usb_sample,0,out);
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return result;
}
/* Offline candidate with stock callback argument order. Return tri-state;
 * the eventual assembly caller MUST translate owned rejection without
 * falling through. This is not yet connected to the installed vendor hook. */
int tt_probe_vendor_reader(void *context,uint32_t setup0,uint32_t setup1,
        uint8_t *data,uint16_t *actual,uint32_t phase) {
    uint32_t command=setup0>>16;
    if (((setup0>>8)&255)!=0x69 || command<TT_USB_OPEN || command>TT_USB_RESULT)
        return 0;
    if (!tt_reader_usb_callback_matches((uintptr_t)context,phase,
                                       (uintptr_t)data,(uintptr_t)actual)) return -1;
    uint8_t private_data[32];
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int result=-1;
    *actual=0;
    unsigned pending=*(volatile const uint32_t *)0x400061acu;
    uint32_t task_count;
    /* Reject before publication. The outer mask remains held through the
     * nested snapshot, dispatch and stock kick; nested masks restore 1.
     * This is conditional on no NMI/DMA list writer, not a global guarantee
     * for other callers of the raw submit/kick entry point. */
    int scheduling_ok=command!=TT_USB_EXECUTE || phase!=2 ||
        tt_reader_task_list_validate(*(volatile const uint32_t *)0x10000060u,
                                    tt_probe_usb_read32,0,&task_count);
    if (scheduling_ok && tt_setup_capture_matches(&tt_probe_capture,&epoch,pending,setup0,setup1)) {
        if (phase==1)
            result=tt_probe_reader_dispatch_guarded(setup0,setup1,phase,data,0,36,actual);
        else if (tt_probe_out_snapshot(setup1>>16,epoch.current,private_data))
            result=tt_probe_reader_dispatch_guarded(setup0,setup1,phase,
                private_data,setup1>>16,sizeof private_data,actual);
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return result;
}
#endif
