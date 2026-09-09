/* Offline lower-handler continuation; NOT an ordinary BL-callable function.
 * Original SETUP words at SP/SP+4, phase=r5, actual=r7, data=r8.
 * Normal-context literal is pinned, not a runtime pointer discovery.
 * 20 is the snapshot's output budget, NOT proof of physical allocation/DMA
 * ownership. Zero received is valid only for the admitted phase-one IN path.
 * Stock request routing and buffer lifetime remain installation gates.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .metadata_lower_entry,"ax",%progbits
.balign 4
.global tt_flash_metadata_lower_entry
.type tt_flash_metadata_lower_entry,%function
.thumb_func
tt_flash_metadata_lower_entry:
    push {r4,lr}
    mov r4,sp
    sub sp,sp,#16
    mov r12,sp
    bic r12,r12,#7
    mov sp,r12
    str r8,[sp,#0]
    str r7,[sp,#4]
    movs r0,#20
    str r0,[sp,#8]
    movs r0,#0
    str r0,[sp,#12]
    ldr r0,=0x100059c4
    ldr r1,[r4,#8]
    ldr r2,[r4,#12]
    mov r3,r5
    bl tt_flash_metadata_result_probe
    mov sp,r4
    pop {r4,lr}
    b.w tt_flash_metadata_claim_branch
.size tt_flash_metadata_lower_entry,.-tt_flash_metadata_lower_entry
.ltorg
