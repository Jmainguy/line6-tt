.syntax unified
.cpu cortex-m3
.thumb
#ifndef TT_RETIRE_TARGET
#define TT_RETIRE_TARGET tt_probe_event_retire
#endif
.section .event_retire_entry,"ax",%progbits
.global tt_probe_event_retire_entry
.type tt_probe_event_retire_entry,%function
.thumb_func
tt_probe_event_retire_entry:
    push {r4,lr}
    mov r4,sp
    mov r12,sp
    bic r12,r12,#7
    mov sp,r12
    bl TT_RETIRE_TARGET
    mov sp,r4
    pop {r4,pc}
.size tt_probe_event_retire_entry,.-tt_probe_event_retire_entry
