# Phase 10 SHARC live direction map

The post-install `P8B1` acquisition read final `SRU_PBEN0..3` as
`0x00041041`, `0x00000001`, `0x00001000`, and `0x00040000`. Each register has
five six-bit pin-buffer fields. Every observed field is the documented boolean
selector LOW (`0`) or HIGH (`1`); decoding yields physical outputs PB1, PB2,
PB3, PB4, PB6, PB13, and PB19. All other DAI pins remain inputs.

Combining direction with the already proven final `SRU_PIN` routes gives this
active boundary map:

| DAI pin | Direction | Internal source when output |
|---|---|---|
| PB1 | output | `DAI_PB14_O` (external clock forwarded by SHARC) |
| PB2 | output | `SPORT4_DA_O` |
| PB3 | output | `SPORT1_DB_O` |
| PB4 | output | `DIT_O` |
| PB6 | output | `SPORT1_DA_O` |
| PB13 | output | `PCG_CLKA_O` |
| PB19 | output | `PCG_FSA_O` |
| PB5, PB7--PB12, PB14--PB18, PB20 | input | not applicable |

This establishes digital direction and internal ownership, not the PCB net or
rear-panel connector associated with each pin. In particular PB14 remains an
external input and is the active PCG-A clock source. PB13/PB19 export PCG-A
timing and are also consumed internally by SRC0 output timing and the DIT path.
PB4 is the dedicated digital-audio-transmitter data output.

The deterministic decoder is `tools/decode_sharc_pben_live.py`; its tests bind
the exact live words and reject reserved bits or non-boolean field selectors.
