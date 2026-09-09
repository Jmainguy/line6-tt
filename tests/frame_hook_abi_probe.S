/* Offline call-wrapper prototype. NO stock entry patches or live addresses.
 * enter(proxy) returns a per-invocation tracking ticket; exit(ticket, result)
 * must preserve stock semantics. Their synchronization is not implemented here.
 * Original targets remain external here; the companion trampoline link test
 * supplies displaced-instruction thunks and inert helper stand-ins.
 */
.syntax unified
.cpu cortex-m3
.thumb
.text
.macro FRAME_WRAPPER name, original, stack_words
.global \name
.type \name,%function
.thumb_func
\name:
    push {r0-r4, lr}
    sub sp, #16
    /* Entry SP is now SP+40. Read only this function's real stack arguments. */
    ldr r4, [sp, #40]
    str r4, [sp, #0]
.if \stack_words >= 2
    ldr r4, [sp, #44]
    str r4, [sp, #4]
.endif
.if \stack_words >= 3
    ldr r4, [sp, #48]
    str r4, [sp, #8]
.endif
    bl tt_probe_hook_enter
    mov r4, r0
    add r3, sp, #16
    ldm r3, {r0-r3}
    bl \original
    str r0, [sp, #16]
    mov r1, r0
    mov r0, r4
    bl tt_probe_hook_exit
    ldr r0, [sp, #16]
    add sp, #32
    pop {r4, pc}
.size \name, .-\name
.endm

FRAME_WRAPPER tt_probe_fixed_hook, tt_probe_original_fixed, 1
FRAME_WRAPPER tt_probe_streamed_hook, tt_probe_original_streamed, 3
FRAME_WRAPPER tt_probe_notification_hook, tt_probe_original_notification, 2
