# Public evidence

This directory contains the small, redistributable evidence needed to audit
the project's central claims. It intentionally excludes Line 6 firmware and
applications, full SD-card images, vendor PDFs, packet captures, Ghidra
projects, executable payloads, device backups, and build artifacts.

`phase9/` contains the accepted clean-path and physical-output measurements.
`phase10/` contains hardware/rate manifests, volatile-memory safety results,
Amp/Main routing evidence, host loopback evidence, and the final stock recovery
inventory. The narrative evidence ledger and exact reproduction procedures are
under `docs/`; the programs which generate or validate the reports are under
`tools/` and `tests/`.

SHA-256 references to excluded inputs are retained in the documentation so an
owner of the same lawfully obtained files can reproduce the analysis without
this repository redistributing those files.
