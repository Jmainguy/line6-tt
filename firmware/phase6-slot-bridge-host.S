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
    b.w phase6_wrapper

.section .payload, "ax", %progbits
.global phase6_wrapper
.type phase6_wrapper, %function
.thumb_func
phase6_wrapper:
    cmp r6, #1
    beq stock_request_1
    cmp r6, #0x69
    beq custom_request
    movs r5, #0
    b.w stock_epilogue
stock_request_1:
    b.w stock_request_1_resume
custom_request:
#ifdef TT_LOWER_READER
    /* Tri-state reader ownership: zero alone may fall through. */
    bl tt_probe_lower_reader
    cmp r0, #0
#ifdef TT_METADATA_DISPATCH
    beq metadata_custom_request
#else
    beq legacy_custom_request
#endif
    cmp r0, #1
    ite eq
    moveq r5, #1
    movne r5, #0
    b.w stock_epilogue
#ifdef TT_METADATA_DISPATCH
metadata_custom_request:
    /* Offline opt-in only; unclaimed reader traffic may reach metadata.
     * Lower entry exits through claimed branch or legacy; no return here. */
    b.w tt_flash_metadata_lower_entry
#endif
legacy_custom_request:
    /* Export the existing entry without changing bytes or activating metadata. */
    .global tt_metadata_legacy_custom
    .thumb_set tt_metadata_legacy_custom, legacy_custom_request
#endif
    ldr r0, [sp, #0]
    ldr r1, [sp, #4]
    mov r2, r8
    mov r3, r7
    push {r5, lr}
    bl phase6_bridge
    cmp r0, #0
    bne custom_done
    ldr r0, [sp, #8]
    ldr r1, [sp, #12]
    mov r2, r8
    mov r3, r7
    ldr r4, [sp, #0]
    bl phase3_monitor
custom_done:
    add sp, sp, #8
    mov r5, r0
    b.w stock_epilogue
