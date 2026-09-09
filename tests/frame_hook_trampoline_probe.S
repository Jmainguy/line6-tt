/* Offline linkage only. Entry branches are separate ELF sections, never
 * applied to firmware. Helpers below are inert ABI stand-ins, NOT guards.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .fixed_patch,"ax",%progbits
    b.w tt_probe_fixed_hook
.section .streamed_patch,"ax",%progbits
    b.w tt_probe_streamed_hook
.section .notification_patch,"ax",%progbits
    b.w tt_probe_notification_hook
.text
.global tt_probe_original_fixed
.type tt_probe_original_fixed,%function
.thumb_func
tt_probe_original_fixed:
    push {r0,r1,r2,r4,r5,r6,r7,lr}
    mov r4,r0
    b.w tt_stock_fixed_resume
.size tt_probe_original_fixed, .-tt_probe_original_fixed
.global tt_probe_original_streamed
.type tt_probe_original_streamed,%function
.thumb_func
tt_probe_original_streamed:
    push {r4,r5,r6,r7,r8,r9,lr}
    b.w tt_stock_streamed_resume
.size tt_probe_original_streamed, .-tt_probe_original_streamed
.global tt_probe_original_notification
.type tt_probe_original_notification,%function
.thumb_func
tt_probe_original_notification:
    push {r0,r1,r2,r4,r5,r6,r7,r8,r9,lr}
    b.w tt_stock_notification_resume
.size tt_probe_original_notification, .-tt_probe_original_notification
#ifndef TT_REAL_ADMISSION_HELPERS
.global tt_probe_hook_enter
.type tt_probe_hook_enter,%function
.thumb_func
tt_probe_hook_enter:
    movs r0,#0
    bx lr
.global tt_probe_hook_exit
.type tt_probe_hook_exit,%function
.thumb_func
tt_probe_hook_exit:
    bx lr
#endif
