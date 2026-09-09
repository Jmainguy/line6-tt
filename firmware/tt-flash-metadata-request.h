/* Offline admission policy only; NOT wired into the stock callback.
 * Fixed addresses prove layout, not current callback ownership or provenance.
 * Rejected owned requests must not fall through to another protocol. */
#ifndef TT_FLASH_METADATA_REQUEST_H
#define TT_FLASH_METADATA_REQUEST_H
#include "tt-reader-usb-layout.h"
#define TT_FLASH_METADATA_COMMAND 0x2au
#define TT_FLASH_METADATA_SIZE 20u
enum tt_flash_request { TT_FLASH_OTHER=0, TT_FLASH_REJECT=-1, TT_FLASH_ADMIT=1 };
static inline enum tt_flash_request tt_flash_metadata_request(
        uintptr_t context, uint32_t setup0, uint32_t setup1, uint32_t phase,
        uintptr_t data, uintptr_t actual, uint32_t capacity, uint32_t received) {
    if (((setup0>>8)&255u)!=0x69u || (setup0>>16)!=TT_FLASH_METADATA_COMMAND)
        return TT_FLASH_OTHER;
    if (setup0 != 0x002a69c0u || setup1 != (TT_FLASH_METADATA_SIZE<<16) ||
        phase!=1 || received!=0 || capacity<TT_FLASH_METADATA_SIZE ||
        !tt_reader_usb_callback_matches(context,phase,data,actual))
        return TT_FLASH_REJECT;
    return TT_FLASH_ADMIT;
}
#endif
