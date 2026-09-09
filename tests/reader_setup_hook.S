/* Offline SETUP observation probe. Replace STR.W with B.W (not BL), so
 * original LR survives. Preserve flags as the displaced STR changes none.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .setup_patch,"ax",%progbits
    b.w tt_probe_setup_intercept
.section .setup_hook,"ax",%progbits
.global tt_probe_setup_intercept
.type tt_probe_setup_intercept,%function
.thumb_func
tt_probe_setup_intercept:
    push {r0-r3,r12,lr}
    mrs r0, apsr
    push {r0,r1}
#ifdef TT_SETUP_LOADABLE
    bl tt_probe_setup_observe_aligned
#else
    bl tt_probe_setup_observe
#endif
    pop {r0,r1}
    msr APSR_nzcvq, r0
    pop {r0-r3,r12,lr}
    str.w r1, [r0,#0x1bc]
    b.w tt_stock_setup_resume
.size tt_probe_setup_intercept, .-tt_probe_setup_intercept
#ifdef TT_SETUP_LOADABLE
.section .setup_copy_patch,"ax",%progbits
    bl tt_probe_setup_copy_entry
.section .setup_hook,"ax",%progbits
.global tt_probe_setup_copy_entry
.type tt_probe_setup_copy_entry,%function
.thumb_func
tt_probe_setup_copy_entry:
    b.w tt_probe_setup_copy_aligned
.size tt_probe_setup_copy_entry, .-tt_probe_setup_copy_entry
#endif
