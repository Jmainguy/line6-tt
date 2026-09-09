/* Offline placement probe. No installed caller or allocated state. Only a
 * privileged task may call this with valid exclusively owned state and a
 * trusted IRQ-updated generation pointer. Never call from an ISR.
 */
#include "tt-reader-cancel-task.h"
#ifdef TT_CANCEL_LOADABLE
/* Loadable zero bytes; invalid timeout keeps this reservation fail-closed.
 * No automatic begin and no caller is wired to use it yet. */
struct tt_reader_cancel_timed tt_probe_cancel_state
    __attribute__((section(".cancel_state")))={0};
#endif
extern void tt_stock_cancel_sleep(uint32_t);
static uint32_t enter(void *unused) {
    (void)unused;
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    return mask;
}
static void leave(void *unused,uint32_t mask) {
    (void)unused;
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
}
static uint32_t generation(void *context) {
    /* Runs under the guard. Stock current-task lookup has no range check. */
    uint32_t current=*(volatile const uint32_t *)0x10007744u;
    uint32_t usb=*(volatile const uint32_t *)0x10004b5cu;
    if (current>=16 || current!=usb) return 0;
    return *(volatile const uint32_t *)context;
}
static uint32_t read32(void *unused,uintptr_t address) {
    (void)unused;
    __asm__ volatile("dmb sy":::"memory");
    uint32_t value=*(volatile const uint32_t *)address;
    __asm__ volatile("dmb sy":::"memory");
    return value;
}
static int write32(void *unused,uintptr_t address,uint32_t value) {
    (void)unused;
    __asm__ volatile("dmb sy":::"memory");
    *(volatile uint32_t *)address=value;
    __asm__ volatile("dsb sy":::"memory");
    /* Issued write, not proof of controller completion or bus-fault recovery. */
    return 1;
}
static uint32_t now(void *unused) {
    return read32(unused,0x10000008u);
}
static int sleep_tick(void *unused,uint32_t argument) {
    (void)unused;
    tt_stock_cancel_sleep(argument);
    /* Stock routine has no status result. Return only acknowledges re-entry. */
    return 1;
}
enum tt_cancel_task_result tt_probe_cancel_task_arm(
        struct tt_reader_cancel_timed *state,volatile const uint32_t *epoch) {
    uint32_t ipsr,control;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control"
                     :"=r"(ipsr),"=r"(control)::"memory");
    /* Reject without touching task-owned state from an IRQ or unprivileged
     * thread. Non-null pointers still must designate trusted valid storage. */
    if (ipsr || (control&1u) || !epoch) return TT_CANCEL_TASK_FAILED;
    uint32_t basepri,faultmask;
    __asm__ volatile("mrs %0, basepri\n mrs %1, faultmask"
                     :"=r"(basepri),"=r"(faultmask)::"memory");
    /* Do not weaken a caller's priority/fault mask to make sleep work. */
    if (basepri || faultmask) return TT_CANCEL_TASK_FAILED;
    static const struct tt_cancel_task_ops ops={
        enter,leave,generation,sleep_tick,{read32,write32,now}
    };
    return tt_cancel_task_step(state,&ops,(void *)epoch);
}
