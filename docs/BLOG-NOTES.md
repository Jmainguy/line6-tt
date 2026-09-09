# Line 6 TT reverse-engineering blog notes

## 2026-08-30 — Programming humor in the firmware

Saved at the user's explicit request: remember the playful framing constants
for a future blog about this project.

- `0xFACEF00D`: reads like “face food.”
- `0xDEADBEEF`: reads like “dead beef.”
- `0xD00FECAF`: `FACEF00D` with its hexadecimal digits reversed. This is
  **not byte reversal**: reversing bytes FA CE F0 0D yields 0D F0 CE FA.

Possible blog wording: “Amid all the disassembly, we found a little firmware
humor: FACEF00D, DEADBEEF, and FACEF00D written backwards. Those memorable
markers also gave us a breadcrumb trail from the LPC firmware into the DSP
image.”

Evidence: [Phase 6 hardware map](PHASE6-HARDWARE-MAP.md), especially DSP-side
transport marker locations, and the exact-match
[DSP marker artifact](../evidence/derived/firmware/phase6/sharc-transport-markers.json).
The artifact records four occurrences of these three values in pinned image
4, first-stream INIT_L48 block 6. LPC-side analysis identifies them as framing
markers; DSP-side matching currently establishes byte locations, not decoded
instruction semantics or proven physical wiring.

Editorial interpretation: the values look like programmer humor, as the user
observed. We have no developer testimony establishing who selected them or
their intended joke. Keep that distinction when writing the blog.

Memory provenance: user request in this task on 2026-08-30; no external
registry read or modified. This is a project-local editorial note, not a
claim that a runtime memory registry was initialized.
