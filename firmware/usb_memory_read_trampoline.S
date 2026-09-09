.syntax unified
.thumb
.section .text
.global usb_memory_read_trampoline
.type usb_memory_read_trampoline,%function

// Exact 16-byte replacement for the stock request-1 IN copy block. BFI
// inserts wIndex (r2 low half) beneath wValue (r1 high half) in the source
// address. The BL halfwords are the stock memcpy call at the same address.
usb_memory_read_trampoline:
    cmp     r5, #1
    bne     1f
    mov     r0, r8
    bfi     r1, r2, #0, #16
    mov     r2, r4
    .hword  0xf075, 0xf823
1:
.size usb_memory_read_trampoline, .-usb_memory_read_trampoline
