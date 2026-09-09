/* Five-argument Thumb ABI shim. Incoming SP must be word aligned and point
 * to valid private argument storage; handles SP mod 8 of zero or four.
 * R0=direction, R1/R2=owner, R3=timeout, [incoming SP]=steps.
 * No stock callsite installed. R12 is caller-saved scratch.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .flush_begin_entry,"ax",%progbits
.global tt_probe_flush_begin_entry
.type tt_probe_flush_begin_entry,%function
.thumb_func
tt_probe_flush_begin_entry:
    push {r4,lr}
    mov r4,sp
    mov r12,sp
    bic r12,r12,#7
    mov sp,r12
    sub sp,sp,#8
    ldr r12,[r4,#8]
    str r12,[sp]
    bl tt_probe_flush_begin_task
    mov sp,r4
    pop {r4,pc}
.size tt_probe_flush_begin_entry,.-tt_probe_flush_begin_entry
