/* Real cancellation handoff -> aligned C initialization -> explicit next stage.
 * Neither success nor failure falls through to stock completion handling. */
.syntax unified
.thumb
.section .cancel_init_entry,"ax",%progbits
.global tt_metadata_cancel_continuation
.type tt_metadata_cancel_continuation,%function
.thumb_func
tt_metadata_cancel_continuation:
    push {r4,r5,r6,lr}
    mov r4,sp
    mov r5,r2
    mov r6,r3
    bic r12,r4,#7
    mov sp,r12
    bl tt_metadata_cancel_init_probe
    mov r2,r5
    mov r3,r6
    mov sp,r4
    pop {r4,r5,r6,lr}
    b.w tt_metadata_cancel_result
.size tt_metadata_cancel_continuation,.-tt_metadata_cancel_continuation
