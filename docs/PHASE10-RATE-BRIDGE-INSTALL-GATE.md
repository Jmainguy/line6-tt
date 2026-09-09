# Phase 10 rate-bridge installation gate

Status: installation package complete; physical modification not performed or
authorized by this document.

The machine-readable contract is
`evidence/derived/firmware/phase10/rate-bridge-install-v1.json`, SHA-256
`510ac905384292a23b70d46c0419584279d62f7f74bb8b5a24e83170a91bb845`.
It is generated only from the pinned official Line 6 schematic and TI TCA9536
datasheet and is covered by focused tests.

## Exact bridge

Use the address-`0x41` `TCA9536DGK`, the 8-pin VSSOP variant:

| Pin | Signal | TT connection |
|---:|---|---|
| 1 | P0 | double-speed pair through two individual 1-kohm resistors |
| 2 | P1 | quad-speed pair through two individual 1-kohm resistors |
| 3 | P2 | unused |
| 4 | GND | measured digital ground |
| 5 | P3/INT | unused |
| 6 | SCL | `TP_SCL` / `I2C_BUS_SCL` |
| 7 | SDA | `TP_SDA` / `I2C_BUS_SDA` |
| 8 | VCC | measured +3.3-V rail |

Place 0.1 uF directly across VCC/GND. P0 connects separately to U8 M1 pin 12
and U9 M3 pin 7. P1 connects separately to U8 M0 pin 11 and U9 M2 pin 8. Each
of those four branches has its own 1-kohm series resistor and its own 10-kohm
pin-side pulldown.

The schematic shows every mode pin directly grounded, without removable strap
resistors. Each pin must therefore be lifted from its ground pad before it is
connected. Never drive an intact grounded pin. With power removed, prove each
lifted pin open to ground and both neighboring IC pins before adding wiring.

## Bring-up boundary

The first power-on uses unchanged known-good 48-kHz firmware and sends no agent
command. All four mode pins must remain below 0.3 V; normal USB playback,
capture, guitar and computer audio must pass before I2C is touched. The first
commanded state is only `00`, while `CODEC_RESET` is asserted. Input readback
must return `00`, the LPC I2C0 baseline must restore exactly, and the complete
48-kHz audio regression must pass again.

The first permitted volatile payload is the read-only command-23 agent in
`PHASE10-TCA9536-DIAGNOSTIC-AGENT.md`. Its register snapshot must match the
fresh-device defaults and external low state before a commanded-`00` agent is
built.

Only that result authorizes building the coherent 96-kHz live candidate. The
192-kHz path remains gated behind sustained 96-kHz duplex operation and exact
rollback. No 32/64-kHz or 44.1-kHz-family work is admitted.
