# Phase 10 SHARC SPI-A ownership boundary

Status: exact initialized-code boundary established; converter identities are
now physical facts, while control-bus ownership remains unresolved. This
analysis is static and performs no USB or device access.

The SHA-pinned ADSP-21489 image-4 control-bus inventory decodes every
initialized L48 instruction. SPI-A has ten direct register accesses, but their
distribution is decisive:

| Register class | Direct accesses |
|---|---:|
| DMA index/modifier/count/chain (`IISPI`..`CPSPI`) | 5 |
| DMA control (`SPIDMAC`) | 2 |
| Peripheral control (`SPICTL`) | 3 |
| Transmit/receive FIFO (`TXSPI`, `RXSPI`, `RXSPI_SHADOW`) | 0 |
| Baud, flags and status (`SPIBAUD`, `SPIFLG`, `SPISTAT`) | 0 |

SPI-B has the corresponding generic DMA/control pattern and is independently
assigned to the LPC/SHARC loader/message transport. The nearby SPI-A and
SPI-B functions share the same dispatch and DMA construction machinery. Two
later SPI-A `SPICTL` address constructors likewise pass a base and runtime
records into the common constructor at PM `0x8c843`; they do not materialize a
codec register transaction.

This proves that initialized SHARC code contains no direct polled SPI-A codec
writer from which a converter register table can be recovered. It does **not**
prove SPI-A is unused: FIFO traffic can be driven through indirect pointers or
DMA descriptors, and boot-kernel or computed transactions remain possible.
Board photographs now identify U8 as a CS4272-CZZ and U9 as a CS4392-KZZ. The
control-port pins on both packages have routed traces, making a controlled
configuration more likely than simple local mode straps. Together with the
absence of TWI references, the later complete transport reconstruction rules
out SPI-A as a converter bus: it is the SHARC-to-LPC outbound DMA/service half,
paired with SPI-B as the inbound parser half. Converter control must therefore
be through hardware mode straps, separately controlled board signals, or an
as-yet-unseen computed/bit-banged path.

Consequences:

1. Treat U8/U9 identity as proven by their markings, but do not authorize
   codec writes from identity alone.
2. Do not treat another raw literal scan as new evidence.
3. Stop treating SPI-A's DMA producer as a codec-control lead. The next proof
   is whether the U8/U9 mode pins are fixed straps or controllable board nets.

Machine evidence:
`evidence/derived/firmware/phase10/sharc-control-bus-inventory-v1.json`, exact
stock image SHA-256
`9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b`.
