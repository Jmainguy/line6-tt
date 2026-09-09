.syntax unified
.cpu cortex-m3
.thumb
.section .flush_capture_entry,"ax",%progbits
.global tt_probe_flush_capture_entry
.type tt_probe_flush_capture_entry,%function
.thumb_func
/* Preserve original SP and R4; quiescence input remains in R0. */
tt_probe_flush_capture_entry:
    push {r4,lr}
    mov r4,sp
    mov r12,sp
    bic r12,r12,#7
    mov sp,r12
    bl tt_probe_flush_capture_task
    mov sp,r4
    pop {r4,pc}
.size tt_probe_flush_capture_entry,.-tt_probe_flush_capture_entry
