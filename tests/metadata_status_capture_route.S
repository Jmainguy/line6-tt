/* Offline branch from stock 10012100, before original ORR r3,#40.
 * Attribution provider: int(original, serial_out, epoch_out), bounded and
 * non-reentrant, same guard retained. No production provider exists yet.
 */
.syntax unified
.thumb
.section .status_patch,"ax",%progbits
.global tt_status_patch
.thumb_func
tt_status_patch:
    b.w tt_status_veneer
.section .status_veneer,"ax",%progbits
.balign 4
.global tt_status_veneer
.thumb_func
tt_status_veneer:
    ldr.w pc,[pc,#0]
    .word tt_status_route
.section .status_route,"ax",%progbits
.global tt_status_route
.type tt_status_route,%function
.thumb_func
tt_status_route:
    push {r0-r7,r12,lr}
    mov r7,sp
    mrs r6,apsr
    mov r4,r3
    bic r12,r7,#7
    mov sp,r12
    sub sp,#8
    mov r0,r4
    mov r1,sp
    add r2,sp,#4
    bl tt_status_attribution_provider
    cmp r0,#1
    bne .Lrestore
    mov r0,r4
    ldr r1,[sp]
    ldr r2,[sp,#4]
    movs r3,#1
    bl tt_metadata_status_capture_probe
.Lrestore:
    mov sp,r7
    msr APSR_nzcvq,r6
    pop {r0-r7,r12,lr}
    orr.w r3,r3,#0x40
    /* A far B.W gets a linker thunk that clobbers r12 after restoration.
     * Literal PC load preserves the original live scratch register too. */
    ldr.w pc,.Lresume
    .balign 4
.Lresume:
    .word tt_status_stock_resume
.size tt_status_route,.-tt_status_route
