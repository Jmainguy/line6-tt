# Actual TT U6 flash acquired over USB

2026-08-31. Two complete, independently requested 524288-byte dumps match
byte-for-byte. Both SHA256:
`eba40153ced5b03790c3f2d1bf67998c59be2306b84b5b9ce1d0b6786ccc17f5`.

Durable copies: `evidence/acquisitions/u6-20260831/u6-first.bin` and
`u6-repeat.bin`. Originals remain in the revision-5 candidate directory
documented in PHASE6-FLASH-PAGE-INSTALL.md. No flash erase/program took place.

## Admission and execution evidence

The device changed from USB 1/95 to 1/96 and returned clean boot-idle bridge
state. A fresh `postboot-active-envelope.bin` matched the installed hash
`deace1139480868e8f148f73c51de1b3bc5cce244ee7f25b12215704f0806811`.
The release client matched pinned SHA
`4e1ad39c15b34a00a7f9132925f6883e691978c3e7e286e0bd05b07ca4ca69cc`.
Only then was `flash-dump <new-file> --confirm-flash-page-firmware` invoked.
Each command returned success with the full size/hash above. All 32768 page
indices were checked by the decoder; disk readback was verified by the client.

The firmware guard admitted every page: that is evidence the sampled STAT
values satisfied VERSION=2, MCINIT=1, CMD=RESET=0 and cached capacity 512KiB.
The entire raw status word was not returned on success; do not invent its
other bits. The stock code's bit2 meaning remains unresolved but was not used
to weaken the guard. A whole dump is not atomic; exact independent agreement
is the stability evidence for these two acquisitions.

## Content checks

Decoded stock images were CRC-validated by `analyze_spifi_footprint.analyze`.
Their header-declared secondary bytes match the actual dump exactly:

| U6 offset, half-open | Observation |
| --- | --- |
| `00000..10000` | Nonempty boot-prefix sector, 54101 bytes equal FF |
| `10000..2d004` | Exact image-00 MainCode secondary |
| `30000..40000` | All 65536 bytes FF |
| `40000..5d004` | Exact image-01 RecoveryCode secondary |
| `60000..70000` | All 65536 bytes FF |
| `70000..80000` | All 65536 bytes FF |

Each all-FF sector hash is
`71189f7fb6aed638640078fba3a35fda6c39c8962e74dcc75935aac948da9063`.
Boot-prefix sector hash is
`3bb7c141f412e3da1900a888645fb8eb67746309f6ca37f787db72fe962e6e3e`.
First four raw little-endian words: `10001ce0 00000115 000001bd 000001bd`.
These are observed words, not yet a proven runtime mapping or loader ABI.

This replaces related-device bootloader inference with actual TT bytes for
the next disassembly. All-FF contents do not prove a sector is unreserved,
nor do they authorize extending MainCode's erase footprint.

## Post-read health and next work

Before, between and after reads: CPUID 412fc231, AIRCR fa050000, SHCSR/IPSR
zero. Bridge stayed idle/error zero, USB enumeration stayed 1/96. Final
playback/capture ring occupancy, counters and error fields were zero, with
the expected ring pointers/capacity. No PCM was opened and no audio recorded.
This is read-path/idle-health acceptance, not audio-load stability or Phase 6
completion.

Next: disassemble the TT boot prefix, establish its load/copy behavior and
sector references, then select and verify the U6 installation path. Preserve
this exact acquisition as the U6 recovery source; do not modify either dump.
