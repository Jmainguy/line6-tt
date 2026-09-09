# Read-only USB memory bridge patch

This first-stage patch extends vendor request `1` without enabling writes. For
an IN request, `wValue` supplies address bits 31..16 and `wIndex` supplies bits
15..0. `wLength` remains capped to one 64-byte EP0 packet by the host tool.

The exact 16-byte inline patch replaces the stock request-1 copy sequence at
runtime `0x10002a8c` (decoded image-0 offset `0x2aec`). Thumb-2 `BFI` combines
the two setup fields without a code cave, and the existing `memcpy` call remains
at its original runtime address. Request `0x68`, response-length bookkeeping,
and every other path remain unchanged.

These sources are an offline patch design. They are not authorization to flash:
the generated machine code, branch targets, changed-byte manifest, image CRCs,
L6IA CRCs, and outer TMF MD5 must all be verified first.
