/* Offline fixed-address snapshot. Caller supplies a trusted private output.
 * Raw cached RAM, not a flash command or atomic hardware-mode observation.
 * Not registered as a USB command and never follows the captured pointer. */
#include <stdint.h>
static inline __attribute__((always_inline)) void put32(uint8_t *p, uint32_t v) {
    p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8);
    p[2]=(uint8_t)(v>>16); p[3]=(uint8_t)(v>>24);
}
__attribute__((section(".flash_metadata")))
unsigned tt_flash_metadata_probe(uint8_t *out, unsigned length) {
    if (!out || length != 20) return 0;
    const volatile uint8_t *id=(const volatile uint8_t *)(uintptr_t)0x10007aa0;
    put32(out,0x31534c46); /* FLS1 */
    out[4]=id[0]; out[5]=id[1]; out[6]=id[2]; out[7]=0;
    put32(out+8,*(const volatile uint32_t *)(uintptr_t)0x10007aa4);
    put32(out+12,*(const volatile uint8_t *)(uintptr_t)0x10007a60);
    put32(out+16,*(const volatile uint32_t *)(uintptr_t)0x10007a9c);
    return 20;
}
