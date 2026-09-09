/* Offline terminal continuation. finish_owned must establish exclusion and
 * attribution, retire the saved cancellation atomically, and return exactly 1.
 * It takes four arguments; it is NOT the five-argument retire_probe ABI.
 * No default implementation/proof flag is supplied. Never package unresolved.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .cancel_terminal,"ax",%progbits
.global tt_metadata_cancel_terminal
.type tt_metadata_cancel_terminal,%function
.thumb_func
tt_metadata_cancel_terminal:
    push {r4,r5,r6,lr}
    mov r4,r1
    mov r5,sp
    bic r12,r5,#7
    mov sp,r12
    cmp r0,#1
    bne .Lfailed
    ldr r12,=0x100059c4
    cmp r1,r12
    bne .Lfailed
    ldr r12,=tt_metadata_cancel_finish_owned
    blx r12
    cmp r0,#1
    bne .Lfailed
    mov sp,r5
    pop {r4,r5,r6,lr}
    ldr.w pc,.Lloop
.Lfailed:
    mov r0,r4
    ldr r1,=0x10004e5c
    mov sp,r5
    pop {r4,r5,r6,lr}
    ldr.w pc,.Lfault
.balign 4
.Lloop: .word tt_reader_task_loop_route
.Lfault: .word tt_reader_task_fault
.size tt_metadata_cancel_terminal,.-tt_metadata_cancel_terminal
