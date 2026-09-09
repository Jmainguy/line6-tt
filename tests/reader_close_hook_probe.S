/* Offline binding-clear interception. Original r0 is the proxy, not context.
 * Invalidate diagnostics before replaying the stock binding clear. Other
 * proxy instances bypass revocation. No reopening/reset of diagnostic IDs.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .close_patch,"ax",%progbits
    b.w tt_probe_close_intercept
.text
.global tt_probe_close_intercept
.type tt_probe_close_intercept,%function
.thumb_func
tt_probe_close_intercept:
    push {r0-r3,r12,lr}
    ldr r3, =0x10003f70
    cmp r0,r3
    bne .Lstock
    bl tt_probe_policy_revoke
.Lstock:
    pop {r0-r3,r12,lr}
    movs r3,#0
    str r3,[r0,#4]
    b.w tt_stock_close_resume
.size tt_probe_close_intercept, .-tt_probe_close_intercept
.ltorg
