# Phase 10 SHARC DPI control routes

## Scope

This note bounds the statically visible SRU2/DPI configuration in the exact TT
2.61 SHARC image 4. It is part of the 96-kHz-first investigation; it does not
authorize a live converter or clock mutation.

The inspected image has SHA-256
`9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b`.
Register definitions and selector fields come from Analog Devices'
*ADSP-214xx SHARC Processor Hardware Reference*, revision 1.1, pinned locally
at SHA-256
`a9534d75e8946af83d5c9e250bb7e212224786b56977d6fec90d88e178f034dc`.

## Result

Across every initialized L48 instruction, the only direct SRU2 references are
the read and write of `SRU2_PIN2` at PM `0x8e645` and `0x8e648`. The intervening
mask `0xfffc0fff` clears bits 12 through 17. Appendix A assigns that six-bit
field to `DPI_PB13_I`, the DPI pin 13 output-source selector; selector zero is
the constant logic-low source. Every other field in `SRU2_PIN2` is preserved.

This sequence therefore disconnects the previous source from DPI13 and selects
logic low. Whether the pin is actually driven still depends on the separate
`SRU2_PBEN2` field. The operation may be a reset, mute, chip-select, or another
board-control transition; the firmware bytes alone do not identify the net.

There are no exact-immediate constructors for any `SRU2_INPUT0..5`,
`SRU2_PIN0..2`, or `SRU2_PBEN0..2` address. Consequently the application code
does not expose a reusable literal block that configures SPI/SPIB clock, data,
flags, and pin enables. Those routes can still be established by computed or
indirect addressing, by the boot kernel, or by retained reset/loader state.

## Consequence for 96 and 192 kHz

The board oscillator and converters physically support 96 and 192 kHz, but a
safe rate transition must also identify the U8/U9 control producer and the
actual chip-select/reset nets. The official schematic now labels DPI13 as the
shared `CODEC_RESET` net; it does not control the hard-grounded rate straps.
The first implementation target remains 96 kHz. A 192-kHz mode is admitted only
after a complete 96-kHz descriptor, DMA, serial-port, DSP, converter, readback,
audio-integrity, and rollback gate passes.

## Reproduction

Run:

```text
PYTHONPATH=tools python tools/sharc_sru2_inventory.py \
  evidence/derived/l6ia/image-04-decoded.bin \
  --output evidence/derived/firmware/phase10/sharc-sru2-inventory-v1.json
python -m unittest tests.test_sharc_sru2_inventory -v
```

The generated report SHA-256 is
`b3d18bfeefee34c340607abdb62a33707b05bde5a4a2c27ef93cc56527f5b19d`.
