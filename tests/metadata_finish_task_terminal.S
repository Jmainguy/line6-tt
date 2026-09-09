/* Offline task terminal, not a host entry or installed stock patch.
 * Same six arguments as tt_metadata_transfer_finish_probe; r4 must also
 * contain stock USB context. Saved identities and exclusion proof are
 * caller-owned. Copy both stack arguments across the aligned call frame.
 * Only the actual cleanup's exact success returns to queue acquisition;
 * never re-retire the now-cleared private record through the generic tail.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .finish_task_terminal,"ax",%progbits
.global tt_metadata_finish_task_terminal
.type tt_metadata_finish_task_terminal,%function
.thumb_func
tt_metadata_finish_task_terminal:
    cmp r0,r4
    bne .Lfailed
    push {r4-r8,lr}
    mov r5,sp
    sub r12,r5,#8
    bic r12,r12,#7
    mov sp,r12
    ldr r6,[r5,#24]
    ldr r7,[r5,#28]
    str r6,[sp]
    str r7,[sp,#4]
    ldr.w r12,.Lfinish
    blx r12
    mov sp,r5
    pop {r4-r8,lr}
    cmp r0,#1
    bne .Lfailed
    ldr.w pc,.Lloop
.Lfailed:
    mov r0,r4
    ldr r1,=0x10004e5c
    ldr.w pc,.Lfault
.balign 4
.Lfinish: .word tt_metadata_transfer_finish_probe
.Lloop: .word tt_reader_task_loop_route
.Lfault: .word tt_reader_task_fault
.size tt_metadata_finish_task_terminal,.-tt_metadata_finish_task_terminal
