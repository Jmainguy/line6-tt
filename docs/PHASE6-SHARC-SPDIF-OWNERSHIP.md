# Phase 6 SHARC S/PDIF ownership

Status: **static ownership proven; live routing and connector correlation open.**

`tools/sharc_spdif_references.py` decodes direct DM peripheral moves in pinned
SHARC image 4. Register names and addresses come from the ADSP-214xx Hardware
Reference register summary. The regression test pins the complete bounded
0x2490..0x24ef inventory so a decoder or image change cannot silently alter
the result.

## Proven references

- `0x8cbb5` loads `R0 = 1`; `0x8cbb6` writes it directly to `DITUSRUPD`.
- The image loads `B4` with `DITUSRBITA0` at `0x8cb97` and with
  `DITUSRBITB0` at `0x8cbac`. This establishes code references to both digital
  transmitter user-bit banks; it does not yet establish the full loop value
  flow.
- Sixteen direct accesses at `0x8cbe6..0x8cc48` read or write `DITCTL`.
- Direct writes cover all six `DITCHANA` and all six `DITCHANB` channel-status
  registers at `0x8cc1f..0x8cc2d`.
- Four references at `0x8cbda..0x8cc12` access `DIRCTL`, proving that the
  image also contains digital-interface receiver control code.
- Two writes at `0x8cf27` and `0x8cf29` target `SRCCTL0`.
- The adjacent initializer directly accesses all twelve Precision Clock
  Generator control, pulse-width and synchronization registers in the
  `0x24c0..0x24cb` range.

This is authoritative static evidence that the SHARC firmware owns digital
transmitter metadata/configuration and contains receiver, sample-rate
converter and precision-clock control paths. It materially strengthens the
case for firmware-controlled Linux USB digital-output and clock configuration.

## What this does not prove

- which routines execute on this TT board or their current register values;
- which DAI/SRU pins reach which physical connector;
- whether electrical S/PDIF and optical outputs are independent or mirrored;
- which PCM source feeds the transmitter;
- a safe runtime setter, supported end-to-end rates, or audible operation.

The Phase 6 gate still needs DAI/SRU route decoding plus bounded live readback
in a known playback state. No device command or write was used for this work.

## Reproduce

```sh
/home/jmainguy/.cache/line6-tt-re-env/bin/python \
  tools/sharc_spdif_references.py
/home/jmainguy/.cache/line6-tt-re-env/bin/python -m pytest \
  tests/test_sharc_spdif_references.py -q -p no:cacheprovider
```
