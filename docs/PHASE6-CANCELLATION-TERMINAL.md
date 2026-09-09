# Cancellation terminal continuation — offline, not installed

2026-08-31. The cancellation worker and terminal now have a tested four-argument
boundary: R0 status, R1 stock USB context, R2 saved serial, R3 saved epoch.
`tests/metadata_cancel_terminal.S` calls `tt_metadata_cancel_finish_owned` only
for DONE (1) and context 0x100059c4. Only an exact return of 1 continues the
reader loop; other outcomes go to the fault continuation with the context and
private event address 0x10004e5c. It does not clear mailboxes itself.

## Verified scope

`tests/test_metadata_cancel_terminal.py` has 12 isolated terminal cases and 14
worker/terminal chain cases. The isolated terminal is compiled twice and its
section bytes compared. Chain tests execute both assembly bodies, including
the five-call retry limit, immediate/delayed success, flush failure, exhaustion,
retirement rejection, and initial rejection. Both task stack alignments are
covered. Modeled leaves clobber caller-saved registers; saved serial/epoch,
callee-saved registers, return address and entry stack pointer must survive.
The chain writes only its stack. Calls to modeled C leaves are 8-byte aligned.

The chain's flush and retirement leaves are models, not a controller simulation
or evidence of physical DMA quiescence. The test linker uses observation stops
at 0x100010xx; these are not production function addresses.

## Concrete remaining integration boundary

`tt_metadata_cancel_retire_probe` takes FIVE arguments, including independent
quiescence from a caller holding exclusion. It cannot be directly bound to the
new FOUR-argument `tt_metadata_cancel_finish_owned` call. Supplying literal 1
would discard the missing proof, not implement it. The new helper is therefore
deliberately unimplemented and absent from the production build.

Current source review establishes these specific constraints:

- `metadata_stock_owner_gate.S` masks admission bookkeeping but restores the
  mask before the stock producer runs. Its writer counter is necessary to drain
  previously admitted wrappers; admission alone is not continuous exclusion.
- `reader_usb_reset_hook.S` revokes a nonidle lease to FAILED before stock reset
  rebuilds DMA storage. A reset-revoked lease cannot satisfy the retirement
  adapter's CUSTOM requirement; it must not be silently converted back.
- The retirement adapter rejects nonzero stock writers, wrong lease/epoch,
  invalid private event identity, and pending IN controller bits. These checks
  are vetoes, not independent proof that every producer has been excluded.
- The full-profile linker still binds `tt_metadata_cancel_terminal` to a test
  stop. This new terminal is not linked into that profile or installed.

Next implementation work is the real four-argument ownership/retirement
provider and bounded fault continuation, with a distinction between an intact
custom reservation and reset revocation. It must establish producer exclusion
and saved-transfer attribution, not merely reuse the test fixture's proof flag.
Only then can this path be linked and evaluated for device installation.

Phase 6 remains incomplete. No USB command, firmware write, reset or request
for physical interaction was made for this change.
