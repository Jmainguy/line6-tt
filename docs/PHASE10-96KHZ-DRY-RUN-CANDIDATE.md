# Phase 10 deterministic 96-kHz dry-run candidate

Status: deterministic resolved-byte assembly complete; intentionally not
flashable.

`tools/build_phase10_96khz_dry_run.py` applies all sixteen exact LPC edits and
the four exact SHARC logical-instruction edits to SHA-pinned stock payloads.
It understands ADI packed-L48 storage rather than treating a six-byte logical
instruction as six contiguous file-order bytes. Every expected source byte is
checked before replacement.

Two independent builds are byte-identical:

| Payload | Candidate SHA-256 |
|---|---|
| LPC image 0 | `13092fcc12c87a6742777e654744965d700eb0e37831948424c92035a1e6478f` |
| SHARC image 4 | `e40cd9d5cede826f87735c55c6337d8493bfcaff149070af3e7ac26dbad22236` |
| manifest | `27f8343561bf39efdf1be92230a3e6807ed838f083c153121dfb109008d39d20` |

The filenames contain `NOT-FLASHABLE` and the manifest carries
`flashable=false`. The official board schematic subsequently proved the
converter rate pins are hard-strapped for single-speed operation. These
payloads deliberately omit the required 96-kHz board restrap and atomic
quiesce/restart handling. Flashing them would start incompatible
clock domains and is prohibited. Their purpose is to prove that every already
resolved rate, USB geometry, buffer, PCG, and reported-rate edit composes
deterministically and can be regenerated from exact stock rollback payloads.

Artifacts are under
`evidence/derived/firmware/phase10/96khz-dry-run-v1/{build1,build2}`.
