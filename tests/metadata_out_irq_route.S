/* Isolated stock boundary replacement. Dispatcher returns 0=legacy, 1=owned;
 * anything else invokes mandatory failure containment before resuming IN.
 * Dispatcher and containment are explicit harness obligations, not implemented
 * here. Neither may leave an owned completion for stock acknowledgement. */
.syntax unified
.thumb
.section .out_irq_patch,"ax",%progbits
.global tt_out_irq_patch
.thumb_func
tt_out_irq_patch:
    b.w tt_out_irq_veneer
.section .out_irq_veneer,"ax",%progbits
.balign 4
.global tt_out_irq_veneer
.thumb_func
tt_out_irq_veneer:
    ldr.w pc,[pc,#0]
    .word tt_out_irq_route
.section .out_irq_route,"ax",%progbits
.global tt_out_irq_route
.thumb_func
tt_out_irq_route:
    push {r0-r7,r12,lr}
    mov r7,sp
    mrs r6,apsr
    mrs r5,primask
    cpsid i
    bic r0,r7,#7
    mov sp,r0
    bl tt_out_irq_dispatch
    cmp r0,#0
    beq .Llegacy
    cmp r0,#1
    beq .Lowned
    bl tt_out_irq_contain
.Lowned:
    dmb sy
    msr primask,r5
    mov sp,r7
    msr APSR_nzcvq,r6
    pop {r0-r7,r12,lr}
    ldr.w pc,.Lowned_resume
.Llegacy:
    dmb sy
    msr primask,r5
    mov sp,r7
    msr APSR_nzcvq,r6
    pop {r0-r7,r12,lr}
    /* Reproduce the two overwritten literal-load/table-load instructions. */
    ldr r2,.Ltable_literal
    ldr r2,[r2]
    ldr r3,[r2,#0x40]
    ldr.w pc,.Llegacy_resume
.balign 4
.Lowned_resume: .word 0x100120ed
.Llegacy_resume: .word 0x100120d9
.Ltable_literal: .word 0x10012304
