.syntax unified
.thumb

// Replacement for the first ten bytes of FUN_100029fc. The stock prologue
// pushes r0/r1 and then overwrites those slots with r1/r2, discarding r0.
// Push r1/r2 directly instead. This preserves the identical stack layout used
// by the rest of the function while leaving the first argument live in r0.
.section .text.entry,"ax",%progbits
.global usb_memory_read_v2_entry
.type usb_memory_read_v2_entry,%function
usb_memory_read_v2_entry:
    push.w  {r1, r2, r4, r5, r6, r7, r8, lr}
    nop
    nop.w
.size usb_memory_read_v2_entry, .-usb_memory_read_v2_entry

// Exact 16-byte replacement at 0x10002a8c. On this request-1 IN path, r0 holds
// wValue, the low half of r2 holds wIndex, the high half of r2 holds wLength,
// r8 is the existing response buffer, and r4 is the isolated bounded length.
// PKHBT constructs (wValue << 16) | wIndex without importing wLength.
.section .text.copy,"ax",%progbits
.global usb_memory_read_v2_copy
.type usb_memory_read_v2_copy,%function
usb_memory_read_v2_copy:
    cmp     r5, #1
    bne     1f
    pkhbt   r1, r2, r0, lsl #16
    mov     r0, r8
    mov     r2, r4
    .hword  0xf075, 0xf823
1:
.size usb_memory_read_v2_copy, .-usb_memory_read_v2_copy
