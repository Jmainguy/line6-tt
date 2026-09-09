.syntax unified
.cpu cortex-m3
.thumb
.section .text.entry,"ax",%progbits
.macro aligned name, target
.global \name
.type \name,%function
.thumb_func
\name:
    push {r4,lr}
    mov r4,sp
    mov r12,sp
    bic r12,r12,#7
    mov sp,r12
    bl \target
    mov sp,r4
    pop {r4,pc}
.size \name,.-\name
.endm
aligned tt_probe_event_post_entry, tt_probe_event_post_arm
aligned tt_probe_event_next_entry, tt_probe_event_next_arm
aligned tt_probe_event_finish_entry, tt_probe_event_finish_arm
