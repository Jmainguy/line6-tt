/* Offline six-argument callback ABI entry. Accept word-aligned stock SP;
 * call C with eight-aligned SP. No hook/registration patch targets this yet.
 * Tri-state return remains unchanged; eventual hook must handle claimed reject.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .ahb_adapter,"ax",%progbits
.balign 4
.global tt_probe_vendor_entry
.type tt_probe_vendor_entry,%function
.thumb_func
tt_probe_vendor_entry:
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
    bl tt_probe_vendor_reader
    mov sp,r4
    pop {r4,pc}
.size tt_probe_vendor_entry,.-tt_probe_vendor_entry

/* SETUP copy has three register arguments, no outgoing stack arguments.
 * Its stock BL continuation is retained in LR, independent of padding. */
.balign 4
.global tt_probe_setup_copy_aligned
.type tt_probe_setup_copy_aligned,%function
.thumb_func
tt_probe_setup_copy_aligned:
    push {r4,lr}
    mov r4,sp
    mov r12,sp
    bic r12,r12,#7
    mov sp,r12
    bl tt_probe_setup_copy
    mov sp,r4
    pop {r4,pc}
.size tt_probe_setup_copy_aligned,.-tt_probe_setup_copy_aligned

/* Zero-argument C helpers reached from interrupt hooks. Outer hooks own
 * register/APSR/PRIMASK restoration; these wrappers only align each C call. */
.macro aligned_zero name,target
.balign 4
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
aligned_zero tt_probe_setup_observe_aligned,tt_probe_setup_observe
aligned_zero tt_probe_policy_revoke_aligned,tt_probe_policy_revoke

#ifdef TT_LOWER_READER
/* Custom ABI at 1000b97c: original SETUP words at SP/SP+4, data=r8,
 * actual=r7, phase=r5. Stock normal constructor fixes context=100059c4.
 * Preserve callee-saved registers so unowned traffic can use legacy route. */
.balign 4
.global tt_probe_lower_reader
.type tt_probe_lower_reader,%function
.thumb_func
tt_probe_lower_reader:
    push {r4,lr}
    mov r4,sp
    sub sp,sp,#8
    mov r12,sp
    bic r12,r12,#7
    mov sp,r12
    str r7,[sp,#0]
    str r5,[sp,#4]
    ldr r0,=0x100059c4
    ldr r1,[r4,#8]
    ldr r2,[r4,#12]
    mov r3,r8
    bl tt_probe_vendor_entry
    mov sp,r4
    pop {r4,pc}
.size tt_probe_lower_reader,.-tt_probe_lower_reader
.ltorg
#endif
