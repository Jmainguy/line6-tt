.syntax unified
.cpu cortex-m3
.thumb

/* Offline Phase-2 host proof.  This is not a functional monitor payload. */

.section .hook, "ax", %progbits
.global phase2_hook
.type phase2_hook, %function
.thumb_func
phase2_hook:
    b.w phase2_veneer
.size phase2_hook, . - phase2_hook

.section .veneer, "ax", %progbits
.global phase2_veneer
.type phase2_veneer, %function
.thumb_func
phase2_veneer:
    ldr.w pc, [pc, #0]
    /* The Thumb function symbol already carries bit zero in an ELF relocation. */
    .word phase2_wrapper
.size phase2_veneer, . - phase2_veneer

.section .payload, "ax", %progbits
.global phase2_wrapper
.type phase2_wrapper, %function
.thumb_func
phase2_wrapper:
    cmp     r6, #1
    beq     stock_request_1
    cmp     r6, #0x69
    beq     reserved_monitor_request

stock_unknown_request:
    movs    r5, #0
    ldr.w   r12, =0x10002aa9
    bx      r12

stock_request_1:
    ldr.w   r12, =0x10002a81
    bx      r12

reserved_monitor_request:
    /* Phase 2 reserves 0x69 but deliberately retains stock rejection. */
    b       stock_unknown_request

    .ltorg
.size phase2_wrapper, . - phase2_wrapper
