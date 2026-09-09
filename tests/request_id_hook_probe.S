/* Offline patch fragment only. No firmware image or live installation.
 * At 10082288 r5=context, r1/r2=list heads, r4=candidate, r3=scratch.
 * Keep stock lock and both collision loops outside this fragment untouched.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .id_patch,"ax",%progbits
    b.w tt_probe_stock_id_step
    nop
    nop
    nop
.text
.global tt_probe_stock_id_step
.type tt_probe_stock_id_step,%function
.thumb_func
tt_probe_stock_id_step:
    ldr.w r4,[r5,#0x3fc]
    ldr r3,=0x10003f60
    cmp r5,r3
    bne .Lstock
    /* Signed positive is exactly the stock partition 1..0x7fffffff. */
    cmp r4,#0
    it le
    movle r4,#1
    adds r3,r4,#1
    cmp r3,#0
    it mi
    movmi r3,#1
    b .Lstore
.Lstock:
    adds r3,r4,#1
.Lstore:
    str.w r3,[r5,#0x3fc]
    b.w tt_stock_id_step_resume
.size tt_probe_stock_id_step, .-tt_probe_stock_id_step
.ltorg
