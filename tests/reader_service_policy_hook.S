/* Replace only the stock BL at 0x10086a82. The C wrapper invokes the original
 * service initializer and returns its exact result after fail-closed policy
 * activation. Offline candidate; no installed patch authority.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .service_policy_patch,"ax",%progbits
    bl tt_probe_service_policy_trampoline
#ifdef TT_ROOT_NEAR
.section .root_lifetime_near,"ax",%progbits
#else
.section .root_lifetime_code,"ax",%progbits
#endif
.global tt_probe_service_policy_trampoline
.type tt_probe_service_policy_trampoline,%function
.thumb_func
tt_probe_service_policy_trampoline:
    movw r12, #:lower16:tt_probe_service_init_and_policy
    movt r12, #:upper16:tt_probe_service_init_and_policy
    bx r12
.size tt_probe_service_policy_trampoline, .-tt_probe_service_policy_trampoline
