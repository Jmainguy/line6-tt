/* Candidate stock-wrapper admission veto, not continuous hardware exclusion.
 * Both wrappers already pushed {r3-r7,lr}; replace their four-byte TST with
 * BL to one shared near veneer. Never call a blocking stock helper masked.
 * Admission releases our local mask; same-task/no-IRQ-producer proof remains.
 */
.syntax unified
.thumb
.section .receive_gate_patch,"ax",%progbits
    bl tt_stock_owner_veneer
.section .transmit_gate_patch,"ax",%progbits
    bl tt_stock_owner_veneer
.section .receive_return_patch,"ax",%progbits
    bl tt_stock_owner_veneer
.section .transmit_return_patch,"ax",%progbits
    bl tt_stock_owner_veneer
.section .stock_owner_veneer,"ax",%progbits
.balign 4
.global tt_stock_owner_veneer
.thumb_func
tt_stock_owner_veneer:
    ldr.w pc,[pc,#0]
    .word tt_stock_owner_gate
.section .stock_owner_gate,"ax",%progbits
.global tt_stock_owner_gate
.type tt_stock_owner_gate,%function
.thumb_func
tt_stock_owner_gate:
    push {r0,r2,r3,r12,lr}
    mrs r0,apsr
    push {r0}
    mrs r12,primask
    cpsid i
    ldr r2,=0x10011fad
    cmp lr,r2
    beq .Lreturn
    ldr r2,=0x10012023
    cmp lr,r2
    beq .Lreturn
    and r2,r1,#7
    cbnz r2,.Lallow
    ldr r2,=tt_metadata_takeover_state
    ldr r3,[r2]
    cmp r3,#0
    bne .Ldeny
    and r2,r1,#0x87
    cmp r2,#0x80
    bne .Lallow
    ldr r2,=tt_probe_submissions
    ldr r3,[r2,#12]
    ldr r0,[r2,#16]
    orrs r3,r0
    ldr r0,[r2,#20]
    orrs r3,r0
    ldr r0,[r2,#28]
    orrs r3,r0
    bne .Ldeny
.Lallow:
    and r2,r1,#7
    cbnz r2,.Lrestore
    ldr r2,=tt_stock_ep0_writers
    ldr r3,[r2]
    adds r3,#1
    beq .Ldeny
    str r3,[r2]
.Lrestore:
    msr primask,r12
    pop {r0}
    msr APSR_nzcvq,r0
    pop {r0,r2,r3,r12,lr}
    tst.w r1,#0x80
    bx lr
.Ldeny:
    msr primask,r12
    pop {r0}
    msr APSR_nzcvq,r0
    pop {r0,r2,r3,r12,lr}
    movs r0,#0
    pop {r3,r4,r5,r6,r7,pc}
.Lreturn:
    and r2,r4,#7
    cbnz r2,.Lreturned
    ldr r2,=tt_stock_ep0_writers
    ldr r3,[r2]
    cmp r3,#0
    beq .Lunderflow
    adds r0,r3,#1
    beq .Lreturned /* saturated/invalid bookkeeping is sticky */
    subs r3,#1
    str r3,[r2]
    b .Lreturned
.Lunderflow:
    mvn r3,#0
    str r3,[r2]
.Lreturned:
    msr primask,r12
    pop {r0}
    msr APSR_nzcvq,r0
    pop {r0,r2,r3,r12,lr}
    mov r0,r7
    pop {r3,r4,r5,r6,r7,pc}
.size tt_stock_owner_gate,.-tt_stock_owner_gate
