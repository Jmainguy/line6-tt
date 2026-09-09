/* Offline software-event tail. Requires constructor-reserved private record.
 * The guard rejects completion codes 2/3; their separate DMA/identity cleanup
 * must finish first. Never run the stock untagged mailbox-clear tail.
 */
.syntax unified
.cpu cortex-m3
.thumb
#ifndef TT_TAIL_NAME
#define TT_TAIL_NAME tt_reader_task_tail_route
#define TT_TAIL_SECTION .task_tail_route
#define TT_TAIL_GUARD tt_probe_event_retire_guard
#endif
.section TT_TAIL_SECTION,"ax",%progbits
.global TT_TAIL_NAME
.type TT_TAIL_NAME,%function
.thumb_func
TT_TAIL_NAME:
    push {r4,r5,r6,lr}
    mov r5,sp
    bic r12,r5,#7
    mov sp,r12
    mov r0,r4
    ldr r1,=0x10004e5c
    ldr.w r12,.Lretire
    blx r12
    mov sp,r5
    pop {r4,r5,r6,lr}
    cmp r0,#1
    beq .Lnext
    mov r0,r4
    ldr r1,=0x10004e5c
    ldr.w pc,.Lfault
.Lnext:
    ldr.w pc,.Lloop
.balign 4
.Lretire:
    .word TT_TAIL_GUARD
.Lfault:
    .word tt_reader_task_fault
.Lloop:
    .word tt_reader_task_loop_route
.size TT_TAIL_NAME,.-TT_TAIL_NAME
