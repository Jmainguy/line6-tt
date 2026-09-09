/* Offline lower-hook continuation, NOT callable with BL / ordinary C ABI.
 * Incoming r1=claimed, r0=stock result; original lower-handler SP and
 * r4..r8 must already be restored. Claimed failures never reach fallback.
 */
.syntax unified
.cpu cortex-m3
.thumb
.section .metadata_claim_branch,"ax",%progbits
.balign 4
.global tt_flash_metadata_claim_branch
.type tt_flash_metadata_claim_branch,%function
.thumb_func
tt_flash_metadata_claim_branch:
    cmp r1,#0
    beq 1f
    cmp r0,#1
    ite eq
    moveq r5,#1
    movne r5,#0
    b.w tt_metadata_stock_epilogue
1:
    b.w tt_metadata_legacy_custom
.size tt_flash_metadata_claim_branch,.-tt_flash_metadata_claim_branch
