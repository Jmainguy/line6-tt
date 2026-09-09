/* Offline next stage. Five calls bound a four-observation attempt even if
 * a callback returns PENDING at exhaustion. Stock sleep is not wall-clock
 * bounded; hardware exclusion remains an integration prerequisite.
 * DONE goes to a separate retirement-admission stage, never releases here.
 * Terminal ABI: r0=status, r1=stock context, r2/r3=saved event serial/epoch.
 * Preserve that identity across every C call and sleep, never reacquire it
 * from whichever event happens to be active after yielding. */
.syntax unified
.thumb
.section .cancel_flush_worker,"ax",%progbits
.global tt_metadata_cancel_result
.type tt_metadata_cancel_result,%function
.thumb_func
tt_metadata_cancel_result:
    cmp r0,#1
    bne .Lfailed
    push {r2,r3,r4,r5,r6,lr}
    mov r4,sp
    bic r12,r4,#7
    mov sp,r12
    movs r5,#5
.Lstep:
    movs r0,#1
    bl tt_probe_flush_entry
    cmp r0,#0
    bne .Ldone
    subs r5,#1
    bne .Lstep
    movs r0,#2
.Ldone:
    mov sp,r4
    pop {r2,r3,r4,r5,r6,lr}
    mov r1,r4
    b.w tt_metadata_cancel_terminal
.Lfailed:
    movs r0,#2
    mov r1,r4
    b.w tt_metadata_cancel_terminal
.size tt_metadata_cancel_result,.-tt_metadata_cancel_result
