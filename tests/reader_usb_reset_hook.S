/* Offline USB0 bus-reset call interception, not installed. The patch replaces
 * one BL, preserving its return address for the original reset routine.
 * Constructor reset is deliberately not intercepted: reader state may not
 * be initialized then. This hook alone is not complete disconnect coverage.
 */
.syntax unified
.cpu cortex-m3
.thumb
#if defined(TT_RESET_LEASE_GUARD) && !defined(TT_SETUP_OBSERVER)
#error "reservation invalidation requires guarded setup observation"
#endif
.section .usb_reset_patch,"ax",%progbits
    bl tt_probe_usb_reset_intercept
.text
.global tt_probe_usb_reset_intercept
.type tt_probe_usb_reset_intercept,%function
.thumb_func
tt_probe_usb_reset_intercept:
#ifdef TT_RESET_LEASE_GUARD
    ldr.w pc,[pc,#0]
    .word tt_probe_usb_reset_lease_body
.size tt_probe_usb_reset_intercept, .-tt_probe_usb_reset_intercept
.section .reset_intercept,"ax",%progbits
.global tt_probe_usb_reset_lease_body
.type tt_probe_usb_reset_lease_body,%function
.thumb_func
tt_probe_usb_reset_lease_body:
#endif
    push {r0-r3,r12,lr}
#ifdef TT_SETUP_OBSERVER
    /* One exclusion interval for both invalidations. Nested helpers restore
     * the already-masked value; restore the entry mask before stock reset.
     */
    mrs r0, primask
    cpsid i
    push {r0,r1}
#ifdef TT_RESET_LEASE_GUARD
    /* Reset is about to rebuild DMA storage outside the wrapper gates.
     * A live/malformed reservation must become sticky FAILED first.
     * Preserve all identities/attempts and leave an idle reservation idle.
     * This is revocation, never DMA retirement or permission to reuse. */
    ldr r1,=tt_metadata_takeover_state
    ldr r2,[r1]
    cbz r2,.Llease_idle
    movs r2,#3 /* TT_TAKEOVER_FAILED */
    str r2,[r1]
.Llease_idle:
#endif
    /* Burn a generation; do not zero/reuse IDs on enumeration reset. */
    bl tt_probe_setup_observe_aligned
#endif
#ifdef TT_SETUP_OBSERVER
    bl tt_probe_policy_revoke_aligned
#else
    bl tt_probe_policy_revoke
#endif
#ifdef TT_SETUP_OBSERVER
    pop {r0,r1}
    dmb sy
    msr primask, r0
#endif
    pop {r0-r3,r12,lr}
#ifdef TT_RESET_LEASE_GUARD
    /* Far tail transfer must not clobber restored r12 with a linker thunk. */
    ldr.w pc,.Lstock_reset
.balign 4
.Lstock_reset: .word tt_stock_usb_reset
.size tt_probe_usb_reset_lease_body, .-tt_probe_usb_reset_lease_body
#else
    b.w tt_stock_usb_reset
.size tt_probe_usb_reset_intercept, .-tt_probe_usb_reset_intercept
#endif
