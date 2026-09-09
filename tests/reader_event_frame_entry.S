/* Offline candidate only. Enter through the stock task constructor ABI.
 * Reserve 12 bytes of private event storage plus saved LR BEFORE the stock
 * prologue, preserving every stock SP-relative local offset. No hook yet.
 * At the verified initial SP 10004e6c, event storage is 10004e5c..10004e68.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .event_frame,"ax",%progbits
.global tt_probe_event_frame_entry
.type tt_probe_event_frame_entry,%function
.thumb_func
tt_probe_event_frame_entry:
    sub sp,sp,#16
    str lr,[sp,#12]
    bl tt_stock_usb_task
    ldr lr,[sp,#12]
    add sp,sp,#16
    bx lr
.size tt_probe_event_frame_entry,.-tt_probe_event_frame_entry
