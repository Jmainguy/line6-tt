/* Offline model-replacement entry hook. Stock already dereferences r0 at
 * entry; it is a valid object whose first word is its owning context.
 * Revoke before stock resolves/registers/sends any replacement. No re-enable.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .model_patch,"ax",%progbits
    b.w tt_probe_model_intercept
.text
.global tt_probe_model_intercept
.type tt_probe_model_intercept,%function
.thumb_func
tt_probe_model_intercept:
    push {r0-r3,r12,lr}
    ldr r2,[r0]
    ldr r3,=0x10003f60
    cmp r2,r3
    bne .Lstock
    bl tt_probe_policy_revoke
.Lstock:
    pop {r0-r3,r12,lr}
    /* Replay the full original four-byte prologue with original registers. */
    push {r0-r8,lr}
    b.w tt_stock_model_resume
.size tt_probe_model_intercept, .-tt_probe_model_intercept
.ltorg
