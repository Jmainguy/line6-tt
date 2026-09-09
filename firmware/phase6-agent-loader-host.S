.syntax unified
.cpu cortex-m3
.thumb
.extern stock_request_1_resume
.extern stock_epilogue

.section .hook, "ax", %progbits
.global phase3_hook
.type phase3_hook, %function
.thumb_func
phase3_hook:
    b.w phase6_agent_wrapper

.section .payload, "ax", %progbits
.global phase6_agent_wrapper
.type phase6_agent_wrapper, %function
.thumb_func
phase6_agent_wrapper:
    cmp r6, #1
    beq stock_request_1
    cmp r6, #0x69
    beq custom_request
    movs r5, #0
    b.w stock_epilogue
stock_request_1:
    b.w stock_request_1_resume
custom_request:
    ldr r0, [sp, #0]
    ldr r1, [sp, #4]
    mov r2, r8
    mov r3, r7
    push {r5, lr}
    bl tt_agent_loader
    cmp r0, #0
    bne custom_done
    ldr r0, [sp, #8]
    ldr r1, [sp, #12]
    mov r2, r8
    mov r3, r7
    ldr r4, [sp, #0]
    bl phase6_bridge
custom_done:
    add sp, sp, #8
    mov r5, r0
    b.w stock_epilogue
