# Phase 10 LPC 96-kHz rewrite sites

The exact TT 2.61 LPC image now has a fail-closed manifest for every resolved
USB audio geometry change. Sixteen same-size edits cover the three 88/96/104
packet choices, the shared 104-byte descriptor stride, both endpoint transfer
ceilings, the capture nominal length, the constructor maximum/nominal pair and
the two live-proven replacement buffer pools.

The occupancy thresholds at 69, 83 and 97 are deliberately unchanged. They
measure occupancy in the fixed 168-word audio rings; they are not packet-byte
constants. The ring remains the minimum-change 168-word design already modeled
as seven 96-kHz microframes.

The USB rate-range descriptor cannot be expressed as a single-constant
substitution. Stock code constructs two 32-bit
48,000 values as low halfword `0xbb80`, high halfword zero. A 96,000 descriptor
requires low halfword `0x7700`, high halfword one for both minimum and maximum,
while leaving the resolution pair zero. The exact branch still holds subtype
value one in `r2`, and its saved `r7` is unused. Five same-size instruction
substitutions therefore preserve `r2`, construct `0x7700` in `r7`, store `r2`
into both high halves and `r7` into both low halves. Changing only the original
`movw` would advertise 30,464 Hz and remains explicitly rejected.

This closes discovery of the LPC geometry and descriptor sites, not the rate transition. The
SHARC, converter, application query and atomic rollback dependencies remain.
