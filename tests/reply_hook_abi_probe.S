/* Offline reply-dispatch interception skeleton, not an installable monitor.
 * Enter at 10082fe8: r6=context, r7=normalized record, SP=512-byte receive
 * buffer, r4=stock stack restore pointer. Helper must obey AAPCS and validate
 * the borrowed record/buffer synchronously; never retain their pointers.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .reply_patch,"ax",%progbits
    b.w tt_probe_reply_intercept
.text
.global tt_probe_reply_intercept
.type tt_probe_reply_intercept,%function
.thumb_func
tt_probe_reply_intercept:
    push {r0-r3,r12,lr}
    mov r0,r6
    mov r1,r7
    add r2,sp,#24
    mov.w r3,#512
    bl tt_probe_reply_dispatch
    cmp r0,#0
    pop {r0-r3,r12,lr}
    bne .Lowned
    /* Replay the displaced moves before stock pending/callback dispatch. */
    mov r0,r6
    mov r1,r7
    b.w tt_stock_reply_resume
.Lowned:
    /* Stock successful cleanup restores SP from r4 and returns 1. */
    b.w tt_stock_reply_done
.size tt_probe_reply_intercept, .-tt_probe_reply_intercept

/* Pass-through stand-in only. Real ownership/parser/clock adapter is absent. */
#ifndef TT_REAL_REPLY_HELPER
.global tt_probe_reply_dispatch
.type tt_probe_reply_dispatch,%function
.thumb_func
tt_probe_reply_dispatch:
    movs r0,#0
    bx lr
#endif
