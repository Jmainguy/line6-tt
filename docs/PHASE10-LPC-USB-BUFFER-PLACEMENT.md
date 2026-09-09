# Phase 10 LPC USB buffer placement

The minimum-change 96-kHz design keeps both existing 168-word audio rings and
relocates only the four-buffer endpoint pools. Two independently inventoried
896-byte gaps in USB SRAM provide symmetric bounded candidates:

| Direction | Candidate range at 96 kHz | Bytes | Guard before next stock object |
|---|---:|---:|---:|
| Capture | `0x2000d480..0x2000d620` | 416 | 480 |
| Playback | `0x2000d880..0x2000da20` | 416 | 480 |

The same gaps can later hold four 200-byte buffers per direction for 192 kHz,
ending at `0x2000d7a0` and `0x2000dba0`, with 96 bytes of guard in each gap.
Neither placement overlaps the generic USB descriptors, stock audio descriptor
arrays, update scratch beginning at `0x2000dc00`, or the volatile-agent window
and worker stack in first AHB SRAM.

Static fit is now proven against the SHA-pinned stock image and the complete
known USB-SRAM allocation inventory. The first gap has no literal candidates;
the second has the four previously classified unaligned instruction-byte
matches, not literal loads. Runtime ownership is deliberately not yet claimed:
this does not exclude computed or DMA access. Before a
descriptor is redirected, both ranges must be repeatedly acquired during live
simultaneous playback/capture and then pass a rollback-journaled volatile
sentinel test. The deterministic candidate report is
`evidence/derived/firmware/phase10/lpc-usb-buffer-placement-v1.json`.
