/* Offline task-loop ingress. Constructor must first reserve the private
 * record at 10004e5c via reader_event_frame_entry.S. No stock patch installed.
 * Fault/stale destinations are mandatory nonreturning lifecycle handlers;
 * they must not drop an active claim or fall through to the stock mailbox tail.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .task_loop_route,"ax",%progbits
.global tt_reader_task_loop_route
.type tt_reader_task_loop_route,%function
.thumb_func
tt_reader_task_loop_route:
.Lnext:
    push {r4,r5,r6,lr}
    mov r5,sp
    bic r12,r5,#7
    mov sp,r12
    mov r0,r4
    ldr r1,=0x10004e5c
    bl tt_probe_event_task_entry
    mov sp,r5
    pop {r4,r5,r6,lr}
    cmp r0,#0
    beq .Lnext /* RETRY follows actual wait, not permission to dispatch */
    cmp r0,#1
    beq .Ldispatch
    cmp r0,#3
    beq .Lstale
    /* PENDING, ERROR and unknown results retain the claim for containment. */
    mov r0,r4
    ldr r1,=0x10004e5c
    b.w tt_reader_task_fault
.Lstale:
    mov r0,r4
    ldr r1,=0x10004e5c
    b.w tt_reader_task_stale
.Ldispatch:
    ldr r3,=0x10004e5c
    ldr r3,[r3,#8]
    subs r3,#1
    cmp r3,#6
    bhi .Linvalid
    /* Original stock compare/table dispatch uses r3=event-1. Do not reread
     * the untagged mailbox selector at 10004b58. Actual use rechecks epoch. */
    ldr.w pc,.Ldispatch_resume
.Linvalid:
    mov r0,r4
    ldr r1,=0x10004e5c
    b.w tt_reader_task_fault
.balign 4
.Ldispatch_resume:
    .word 0x10012819
.size tt_reader_task_loop_route,.-tt_reader_task_loop_route
