/* Six-argument aligned bridge; NOT the stock one-argument prime call ABI.
 * Caller must supply real ownership, I/O and deadline/step arguments.
 * Preserve exact incoming word-aligned SP and r4; return task action in r0. */
.syntax unified
.cpu cortex-m3
.thumb
.section .metadata_task_entry,"ax",%progbits
.balign 4
.global tt_metadata_task_aligned_entry
.type tt_metadata_task_aligned_entry,%function
.thumb_func
tt_metadata_task_aligned_entry:
    push {r4,lr}
    mov r4,sp
    sub sp,sp,#8
    mov r12,sp
    bic r12,r12,#7
    mov sp,r12
    ldr r12,[r4,#8]
    str r12,[sp,#0]
    ldr r12,[r4,#12]
    str r12,[sp,#4]
    bl tt_metadata_task_start_probe
    mov sp,r4
    pop {r4,pc}
.size tt_metadata_task_aligned_entry,.-tt_metadata_task_aligned_entry
