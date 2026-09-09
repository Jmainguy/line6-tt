# TT U6 read-only acquisition gate

U6 is the only confirmed rewritable code store not present in either complete
SD acquisition. This procedure is intentionally an acquisition gate, not a
programming procedure. **No erase, write, status-register write, protection
change, or voltage experiment is permitted.**

## Evidence before attachment

- The fitted CPU is the flashless `LPC1820FBD144`.
- The photographed U6 marking is consistent with Winbond's 4-Mbit
  `W25Q40CL` family: 512 KiB, 2.3--3.6 V serial NOR.
- The related AMPLIFi 75 dump is exactly 512 KiB. Its SD image-0 secondary is
  byte-identical to SPI offset `0x10000`; SD image-1 secondary is byte-identical
  to SPI offset `0x40000`. These are proven Main/Recovery SPIFI banks.
- TT 2.61 declares the same bank locations and its two complete secondary
  payloads fit U6 exactly. The missing evidence is consequently concentrated
  in the bootcode prefix, remaining bytes, and exact TT bank/state contents.
  The AMPLIFi 75 dump remains comparative and must never be written to the TT.
- NXP documents that the LPC18xx ROM can boot USART0, USB0/1, SSP0 SPI, or
  SPIFI according to `P2_9/P2_8/P1_2/P1_1`. That proves boot-source selection,
  not an external-flash readback command. Do not change these straps merely to
  test an assumption.

## Required hardware observations

Before connecting a reader, capture focused, perpendicular photographs of U6
and its package dot/notch, both PCB sides around U6/U3/P2/reset/ground, P2 with
its square pad visible, and the PCB revision and nearby zero-ohm links.

With all TT cables and power removed, continuity-map U6 pads to P2, ground,
the local decoupling capacitor, and LPC pins. Do not infer the P2 order from
the six-hole shape. The current photograph does not reveal enough routing to
call P2 UART, SWD, JTAG, or SPI.

For the standard Winbond SOIC-8 package, the datasheet pin functions are
`/CS`, `DO/IO1`, `/WP/IO2`, GND, `DI/IO0`, CLK, `/HOLD/IO3`, and VCC around
pins 1 through 8. Use this ordering only after pin 1 and the fitted package
have been confirmed.

## Electrical gate

- Disconnect 9-V power, USB, audio, S/PDIF, optical, and all other cables.
- Verify U6 VCC-to-ground voltage is zero before attachment.
- Measure the reader target voltage as 3.3 V. Never attach a 5-V output.
- Connect ground first and remove it last.
- An in-circuit reader can back-power the LPC and other rails through U6. If
  current draw, VCC, or logic levels are abnormal, stop; do not raise voltage.
- If the unpowered LPC contends with the bus, prefer an isolated/desoldered
  read by a technician. Holding reset is not assumed to isolate the pins until
  that behavior and the routing are proven on this board.

## Acquisition and acceptance

The `flashrom` programmer argument must match the identified reader; do not
substitute a guessed name. Capture the environment first:

```sh
date --iso-8601=seconds
lsusb
flashrom --version
flashrom -p <verified-reader> --flash-name
```

Require identification consistent with a 512-KiB Winbond part. Perform two
complete reads separated by a full clip/reader disconnect and reconnection:

```sh
flashrom -p <verified-reader> -r tt-u6-pass1.bin
flashrom -p <verified-reader> -v tt-u6-pass1.bin

flashrom -p <verified-reader> -r tt-u6-pass2.bin
flashrom -p <verified-reader> -v tt-u6-pass2.bin

stat -c '%n %s' tt-u6-pass1.bin tt-u6-pass2.bin
sha256sum tt-u6-pass1.bin tt-u6-pass2.bin
b2sum tt-u6-pass1.bin tt-u6-pass2.bin
cmp --silent tt-u6-pass1.bin tt-u6-pass2.bin
```

Acceptance requires two 524,288-byte files, equal SHA-256 and BLAKE2b hashes,
successful byte comparison, and no write/erase log. A single plausible read is
insufficient. Copy both into immutable evidence paths before analysis.

## First analysis after acceptance

1. Validate the Cortex-M vector table and executable extent.
2. Compare structure and function signatures with the AMPLIFi 75 dump without
   assuming compatible offsets.
3. Locate runtime targets corresponding to TT imports in `0x1007xxxx`,
   especially `0x1007e8e0`.
4. Recover request `0x68`, UUE commands 1--12, SD slot selection, integrity,
   and rollback behavior.
5. Determine whether command 11/12 has a bounded image-store read domain.
6. Only then compare the device-side transaction with the Rust updater. No
   live Begin/command-7 probe precedes that comparison.

Official references:

- NXP UM10430: <https://www.nxp.com/docs/en/user-guide/UM10430.pdf>
- NXP AN11239: <https://www.nxp.com/docs/en/application-note/AN11239.pdf>
- Winbond W25Q40CL documentation:
  <https://www.winbond.com/hq/support/documentation/?__locale=en&category=%2F.categories%2Fresources%2Fdatasheet%2F&family=%2Fproduct%2Fcode-storage-flash-memory%2Fserial-nor-flash%2Findex.html&line=%2Fproduct%2Fcode-storage-flash-memory%2Findex.html&pno=W25Q40CL>
