# Publishing firmware reverse-engineering work

Publish a useful, reviewable project without redistributing inputs the user
does not own or cannot license.

## Include

- original source code and build instructions;
- protocol descriptions and independently written data structures;
- hashes and filenames needed to identify user-supplied inputs;
- scripts that reproduce transformations from those inputs;
- small derived manifests, decoded metadata, and measurement summaries;
- safety warnings, recovery requirements, tested versions, and hardware
  limitations;
- an evidence ledger that distinguishes findings from hypotheses.

## Exclude by default

- vendor firmware and extracted binary images;
- installers, proprietary drivers, applications, and manuals;
- full disk or flash images and device backups;
- packet captures, raw recordings, memory dumps, and bulky decompiler projects;
- user credentials, tokens, serial numbers, Bluetooth addresses, and other
  device- or account-specific identifiers.

Small binary assets needed for the original application may be included only
when their provenance and redistribution status are clear.

## Product documentation

Lead with what the tool does, supported hardware, installation, first use,
common operations, safety, and known limits. Link to detailed protocol,
firmware, hardware, and chronological research documents. Remove transient
phrases such as “current inputs,” “next probe,” and “result so far” once the
accepted scope is complete.

State experimental status and brick risk plainly. Do not imply vendor
affiliation or endorsement. Use trademark names only as needed to identify
compatible hardware.
