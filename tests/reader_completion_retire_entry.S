.syntax unified
.cpu cortex-m3
.thumb
.section .completion_retire_entry,"ax",%progbits
.global tt_probe_completion_retire_entry
.type tt_probe_completion_retire_entry,%function
.thumb_func
tt_probe_completion_retire_entry:
    push {r4,lr}
    mov r4,sp
    mov r12,sp
    bic r12,r12,#7
    mov sp,r12
    bl tt_probe_completion_retire_task
    mov sp,r4
    pop {r4,pc}
.size tt_probe_completion_retire_entry,.-tt_probe_completion_retire_entry
