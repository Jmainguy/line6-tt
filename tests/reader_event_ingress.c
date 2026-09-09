/* Stock callback ABI adapter, linked offline but not registered. */
#include <stdint.h>
extern volatile const uint32_t tt_event_epoch;
extern int tt_probe_event_post_arm(uint32_t,volatile const uint32_t *);
__attribute__((section(".event_ingress")))
int tt_probe_event_ingress(void *context,uint32_t event,void *user) {
    /* Compare scalars; never dereference callback-supplied pointers. */
    if ((uintptr_t)context!=0x100059c4u || user || event<1 || event>7) return 0;
    uint32_t ipsr,control;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control"
                     :"=r"(ipsr),"=r"(control)::"memory");
    /* Handler mode is privileged even if interrupted thread has nPRIV set. */
    if (!ipsr && (control&1u)) return 0;
    return tt_probe_event_post_arm(event,&tt_event_epoch);
}
