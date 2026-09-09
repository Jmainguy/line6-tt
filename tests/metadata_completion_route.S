/* Offline replacement for task instructions starting at 10012f1c.
 * Entry: r4=context, r3=original vendor callback, original task stack.
 * Stock task entry must be privileged. Save/acquire the shared guard here;
 * the decision validates task identity under it. Restore the incoming mask
 * before either stock callback/continuation or cancellation handoff.
 * CANCEL transfers to a separate mandatory continuation: it MUST preserve
 * ownership, revalidate after this released guard, and never return to stock
 * fallback. An incoming outer mask remains an outer owner's responsibility.
 * This file does not patch stock or implement that cancellation worker.
 */
.syntax unified
.thumb
.section .completion_route,"ax",%progbits
.global tt_metadata_completion_route
.type tt_metadata_completion_route,%function
.thumb_func
tt_metadata_completion_route:
    push {r0-r7,r12,lr}
    mov r7,sp
    mrs r6,primask
    cpsid i
    bic r0,r7,#7
    mov sp,r0
    mov r0,r4
    movs r1,#3
    bl tt_metadata_completion_probe
    cmp r0,#0
    beq .Llegacy
    cmp r0,#1
    beq .Lcomplete
    /* Unknown decisions fail closed to the same cancellation destination. */
    /* Carry the guarded active-event identity in caller-clobbered r2/r3.
     * This is an identity snapshot, NOT cleanup or hardware authority. */
    ldr r0,=tt_probe_events+96
    ldr r2,[r0]
    ldr r3,[r0,#4]
    str r2,[r7,#8]
    str r3,[r7,#12]
    dmb sy
    msr primask,r6
    mov sp,r7
    pop {r0-r7,r12,lr}
    mov r0,r4
    movs r1,#2
    b.w tt_metadata_cancel_continuation
.Lcomplete:
    dmb sy
    msr primask,r6
    mov sp,r7
    pop {r0-r7,r12,lr}
    movs r0,#1
    ldr.w pc,.Lstock_return
.Llegacy:
    dmb sy
    msr primask,r6
    mov sp,r7
    pop {r0-r7,r12,lr}
    mov r0,r4
    movs r1,#3
    blx r3
    ldr.w pc,.Lstock_return
.balign 4
.Lstock_return:
    /* Avoid a far B.W linker thunk clobbering the restored/post-callback
     * r12 at the stock instruction continuation. Cancellation exits use a
     * separate function ABI where r12 is explicitly caller-clobbered. */
    .word tt_metadata_stock_phase3_return
.size tt_metadata_completion_route,.-tt_metadata_completion_route
