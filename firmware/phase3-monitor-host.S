.syntax unified
.cpu cortex-m3
.thumb

.section .hook, "ax", %progbits
.global phase3_hook
.type phase3_hook, %function
.thumb_func
phase3_hook:
    b.w phase3_veneer
.size phase3_hook, . - phase3_hook

.section .veneer, "ax", %progbits
.global phase3_veneer
.type phase3_veneer, %function
.thumb_func
phase3_veneer:
    ldr.w pc, [pc, #0]
    .word phase3_wrapper
.size phase3_veneer, . - phase3_veneer

.section .payload, "ax", %progbits
.global phase3_wrapper
.type phase3_wrapper, %function
.thumb_func
phase3_wrapper:
    cmp     r6, #1
    beq     stock_request_1
    cmp     r6, #0x69
    beq     monitor_request

stock_unknown_request:
    movs    r5, #0
    ldr.w   r12, =0x10002aa9
    bx      r12

stock_request_1:
    ldr.w   r12, =0x10002a81
    bx      r12

monitor_request:
    ldr     r0, [sp, #0]
    ldr     r1, [sp, #4]
    mov     r2, r8
    mov     r3, r7
    push    {r5, lr}
    bl      phase3_monitor
    add     sp, sp, #8
    mov     r5, r0
    ldr.w   r12, =0x10002aa9
    bx      r12

    .ltorg
.size phase3_wrapper, . - phase3_wrapper
