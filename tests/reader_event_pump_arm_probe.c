/* Isolated ARM fit only. Entry callers must enforce execution-mode/task/mask
 * admission, valid epoch pointer and exclusively owned nonaliasing outputs.
 * No IRQ registration or task-loop replacement is performed here.
 */
#include "tt-reader-event-pump.h"
#include "tt-reader-task-list.h"
extern int tt_stock_event_signal(void *);
extern int tt_stock_event_wait(void *);
struct tt_reader_events tt_probe_events __attribute__((section(".events_state")))={0};
static uint32_t enter(void *unused) {
    (void)unused; uint32_t mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    return mask;
}
static void leave(void *unused,uint32_t mask) {
    (void)unused;
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
}
static uint32_t epoch(void *p) { return *(volatile const uint32_t *)p; }
static uint32_t read32(void *unused,uintptr_t address) {
    (void)unused; return *(volatile const uint32_t *)address;
}
static int signal_event(void *p) {
    uint32_t mask=enter(p),count;
    int ok=tt_reader_task_list_validate(read32(0,0x10000060),read32,0,&count);
    /* Keep software writers excluded from preflight through stock traversal.
     * NMI/DMA mutation and task semantics remain separate requirements. */
    if (ok) ok=tt_stock_event_signal((void *)0x10004b60)==0;
    leave(p,mask);
    return ok;
}
static int wait_event(void *unused) {
    (void)unused;
    return tt_stock_event_wait((void *)0x10004b60)==0;
}
/* Zero-code alias so completion ingress uses the same guarded list preflight. */
__asm__(".global tt_probe_event_signal_internal\n"
        ".thumb_set tt_probe_event_signal_internal, signal_event");
static const struct tt_event_pump_ops ops={enter,leave,epoch,signal_event,wait_event};
int tt_probe_event_post_arm(uint32_t code,volatile const uint32_t *generation) {
    return tt_event_post(&tt_probe_events,code,&ops,(void *)generation);
}
enum tt_event_next tt_probe_event_next_arm(struct tt_reader_event *out,
        volatile const uint32_t *generation) {
    return tt_event_next_step(&tt_probe_events,out,&ops,(void *)generation);
}
int tt_probe_event_finish_arm(uint32_t serial) {
    uint32_t mask=enter(0);
    int ok=tt_events_finish(&tt_probe_events,serial);
    leave(0,mask);
    return ok;
}
