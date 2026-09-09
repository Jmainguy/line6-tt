/* Offline eight-argument entry, NOT the six-argument stock callback ABI.
 * Accept word-aligned SP; preserve all inputs and restore exact incoming SP.
 * No capacity/provenance is invented and the tri-state result is unchanged. */
.syntax unified
.cpu cortex-m3
.thumb
.section .metadata_entry,"ax",%progbits
.balign 4
.global tt_flash_metadata_aligned_entry
.type tt_flash_metadata_aligned_entry,%function
.thumb_func
tt_flash_metadata_aligned_entry:
    push {r4,lr}
    mov r4,sp
    sub sp,sp,#16
    mov r12,sp
    bic r12,r12,#7
    mov sp,r12
    ldr r12,[r4,#8]
    str r12,[sp,#0]
    ldr r12,[r4,#12]
    str r12,[sp,#4]
    ldr r12,[r4,#16]
    str r12,[sp,#8]
    ldr r12,[r4,#20]
    str r12,[sp,#12]
    bl tt_flash_metadata_admit_probe
    mov sp,r4
    pop {r4,pc}
.size tt_flash_metadata_aligned_entry,.-tt_flash_metadata_aligned_entry
