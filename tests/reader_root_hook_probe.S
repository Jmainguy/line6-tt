/* Offline root-initialization lifetime interception. Never re-enable policy. */
.syntax unified
.cpu cortex-m3
.thumb
.section .root_init_patch,"ax",%progbits
    b.w tt_probe_root_intercept
#ifdef TT_ROOT_NEAR
.section .root_lifetime_near,"ax",%progbits
#else
.section .root_lifetime_code,"ax",%progbits
#endif
.global tt_probe_root_intercept
.type tt_probe_root_intercept,%function
.thumb_func
tt_probe_root_intercept:
    push {r0-r3,r12,lr}
    bl tt_probe_policy_revoke
    pop {r0-r3,r12,lr}
    /* Replay exact four-byte prologue at100832da, before argument checks. */
    push {r4-r8,lr}
    b.w tt_stock_root_resume
.size tt_probe_root_intercept, .-tt_probe_root_intercept
