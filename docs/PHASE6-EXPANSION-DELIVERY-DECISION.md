# Phase 6 expansion and delivery decision

2026-08-31. This is an implementation decision record, not installation approval.

## What the current limit means

The experimental executable range `1402d100..14030000` is 12,032 bytes.
Its end preserves MainCode's existing two-sector erase footprint. It is not
the end of the flash chip and not a recovered limit in the stock copy loop.
MainCode's secondary begins at U6 offset `10000`; RecoveryCode's begins at
`40000`. Both destinations come from the decoded TT 2.61 headers. Current
Main erases `10000..30000`; Recovery erases `40000..60000`, half-open.

Extending Main into `30000..40000` would add one 64-KiB sector and make the
candidate range 77,568 bytes. That is header/erase arithmetic, NOT evidence
that the intervening sector is unused or safe to erase. Existing linker and
packager limits remain unchanged.

## New execution evidence

`tests/test_stock_spifi_copy_emulation.py` now executes the pinned stock
`100848e8` copy routine with secondary lengths `20001`, `20600`, and `30000`.
The real geometry getters execute; stream reads and flash methods are modeled.
For all three cases the routine:

- returns successfully with its stack restored;
- erases exactly offsets `10000`, `20000`, `30000`, before any page write;
- programs the expected consecutive 256-byte pages with matching payload;
- never programs or erases Recovery's starting sector at `40000`.

The middle case is a page-rounded example covering the current approximate
integration deficit; it is not an actual fully linked candidate size. The
maximum case ends at the Recovery boundary. These tests establish only that
the copier does not enforce the original two-sector size. They do not execute
updater admission, the flash controller, flash-mode transitions, or boot.

Validation: copy emulation, footprint and pinned backend suites: **38 passed
in 1.16s**. No TT command or firmware installation was performed.

## Delivery is a separate prerequisite

The accepted v3 bridge commits MainCode's SD slot. It deliberately has no U6
erase/program operation. Stock updater finalization can call the U6 copier,
but replacing the SD secondary does not establish that U6 has changed.
Therefore, neither a larger ELF nor a successful SD commit proves executable
flash installation. This applies to the original 12-KiB tail as well as an
expanded one.

The stock flash initializer predicts cached JEDEC bytes at `10007aa0..7aa3`
and cached capacity at `10007aa4..7aa8`. The installed general reader does not
admit those addresses. No live identity/capacity observation exists in this
analysis. The evidence and byte-pinned constructors are in
`test_stock_spifi_backend.py` and `PHASE6-ADDITIONAL-MEMORY.md`.

## Next implementation priority

Stop treating code-size reduction within the two-sector limit as the only
route. First obtain the fixed cached flash metadata through a small candidate
using the already live-tested snapshot/SD-bridge path. Assess whether a
temporary diagnostic build can replace an existing snapshot without changing
the transport or requiring the entire experimental EP0 lifecycle. Preserve
the accepted image for USB rollback and keep the final feature scope intact.

Then establish TT-specific sector contents/ownership and a bounded U6 delivery
path with execution-from-RAM, interrupt dependencies, verification and rollback
accounted for. A flash capacity value alone is not sector-ownership evidence.
Only after those findings select the final region and integrate the full
control/recovery code. Phase 6 and phases 7–10 remain incomplete.
