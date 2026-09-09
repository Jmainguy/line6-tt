/* Offline request router, NOT connected to the stock USB callback.
 * Caller must prove phase provenance and supply actual received byte count,
 * not substitute setup.wLength. Backend pointers are trusted firmware code.
 */
#ifndef TT_READER_DISPATCH_H
#define TT_READER_DISPATCH_H
#include <stdint.h>
#include <stddef.h>
enum tt_reader_command {
    TT_USB_OPEN=0x30, TT_USB_STATUS, TT_USB_PREPARE,
    TT_USB_RECEIPT, TT_USB_EXECUTE, TT_USB_RESULT
};
struct tt_reader_backend {
    int (*open)(const uint8_t *, uint32_t);
    int (*status)(uint8_t *);
    int (*prepare)(const uint8_t *, uint32_t, uint32_t *);
    int (*receipt)(uint8_t *);
    int (*execute)(const uint8_t *, uint32_t);
    int (*latest_result)(uint8_t *);
};
/* Return 0 for another protocol, -1 for a rejected owned request, 1 handled.
 * No owned malformed request may fall through into stock/another protocol.
 * On rejection, *actual is zero; output buffer is untouched by the router.
 * Backends must obey bounded output and rejection contracts themselves.
 */
static inline int tt_reader_dispatch(const struct tt_reader_backend *backend,
        uint32_t setup0, uint32_t setup1, uint32_t phase, uint8_t *data,
        size_t received, size_t capacity, uint16_t *actual) {
    uint32_t command=setup0>>16;
    if (((setup0>>8)&255)!=0x69 || command<TT_USB_OPEN || command>TT_USB_RESULT)
        return 0;
    if (!actual) return -1;
    *actual=0;
    if (!backend || (setup1&65535)) return -1;
    unsigned is_in=command==TT_USB_STATUS || command==TT_USB_RECEIPT || command==TT_USB_RESULT;
    unsigned required=command==TT_USB_OPEN?16:command==TT_USB_STATUS?24:
        command==TT_USB_PREPARE?32:command==TT_USB_EXECUTE?24:36;
    if ((setup0&255)!=(is_in?0xc0u:0x40u) || (setup1>>16)!=required) return -1;
    if (!is_in && phase==1) return received==0?1:-1; /* setup only */
    if (phase!=(is_in?1u:2u) || !data || capacity<required ||
        received!=(is_in?0u:required)) return -1;
    int result;
    uint32_t internal_id;
    switch(command) {
    case TT_USB_OPEN:
        if (!backend->open) return -1;
        result=backend->open(data,required); break;
    case TT_USB_STATUS:
        if (!backend->status) return -1;
        result=backend->status(data); break;
    case TT_USB_PREPARE:
        if (!backend->prepare) return -1;
        result=backend->prepare(data,required,&internal_id); break;
    case TT_USB_RECEIPT:
        if (!backend->receipt) return -1;
        result=backend->receipt(data); break;
    case TT_USB_EXECUTE:
        if (!backend->execute) return -1;
        result=backend->execute(data,required);
        /* BUSY is accepted without publication; host must query/retry boundedly.
         * PUBLISHED must never be retried because the reply is merely delayed.
         */
        return result==0 || result==16 ? 1:-1;
    default:
        if (!backend->latest_result) return -1;
        result=backend->latest_result(data); break;
    }
    if (result<=0) return -1;
    if (is_in) *actual=(uint16_t)required;
    return 1;
}
#endif
