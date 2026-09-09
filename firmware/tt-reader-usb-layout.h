/* Pinned normal MainCode layout. Compare scalar pointers BEFORE dereferencing
 * runtime table pointers. Matching addresses alone do not prove DMA ownership.
 */
#ifndef TT_READER_USB_LAYOUT_H
#define TT_READER_USB_LAYOUT_H
#include <stdint.h>
#define TT_USB_CONTEXT 0x100059c4u
#define TT_USB_DTD_BASE 0x2000d000u
#define TT_USB_QH_BASE 0x2000c800u
#define TT_USB_EP0_OUT_BUFFER (TT_USB_CONTEXT+0x2au)
#define TT_USB_EP0_IN_BUFFER (TT_USB_CONTEXT+0x6au)
/* Stock vendor adapter supplies the IN scratch buffer even for an OUT
 * request's phase-1 setup callback. These are scalar checks, not reads. */
static inline int tt_reader_usb_callback_matches(uintptr_t context,
        uint32_t phase,uintptr_t data,uintptr_t actual) {
    if (context!=TT_USB_CONTEXT) return 0;
    if (phase==1) return data==TT_USB_EP0_IN_BUFFER && actual==context+0x124u;
    if (phase==2) return data==TT_USB_EP0_OUT_BUFFER && actual==context+0x11cu;
    return 0;
}
static inline int tt_reader_usb_layout_matches(uintptr_t context,
        uintptr_t dtd_base,uintptr_t qh_base,uintptr_t out_buffer) {
    return context==TT_USB_CONTEXT && dtd_base==TT_USB_DTD_BASE &&
        qh_base==TT_USB_QH_BASE && out_buffer==TT_USB_EP0_OUT_BUFFER;
}
#endif
