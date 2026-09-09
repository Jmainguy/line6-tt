# SHARC control-bus inventory

The official ADSP-214xx Hardware Reference Rev 1.1 Appendix B defines these
control-bus register families:

- SPI-A at DM `0x1000..0x1084`
- SPI-B at DM `0x2800..0x2884`
- TWI at DM `0x4400..0x448c`

`tools/sharc_control_bus_inventory.py` decodes every initialized L48
instruction in exact stock image 4 SHA-256
`9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b`.
It inventories both direct Type10a accesses and exact recognized address
immediates.

| Family | Direct accesses | Exact address constructors |
|---|---:|---:|
| SPI-A | 10 | 2 |
| SPI-B | 10 | 1 |
| TWI | 0 | 0 |

The direct set covers control and DMA descriptor registers for both SPI ports;
FIFO data accesses can still be indirect. Existing call-chain evidence assigns
SPI-B to LPC/SHARC loader and message transport. SPI-A remains the only
statically visible SHARC hardware-control candidate. The complete absence of
TWI register references proves stock initialized SHARC code does not directly
use that peripheral; it does not exclude computed addresses, bit-banged GPIO,
boot-kernel-only traffic, or hardware straps.

The register-class follow-up in `PHASE10-SHARC-SPI-A-OWNERSHIP.md` shows that
SPI-A's ten direct accesses are only control plus DMA bookkeeping. Initialized
code has zero direct accesses to TXSPI, RXSPI/RXSPI_SHADOW, SPIBAUD, SPIFLG or
SPISTAT. Therefore this inventory does not expose a direct polled codec writer
or a recoverable literal codec initialization table.

The deterministic report is
`evidence/derived/firmware/phase10/sharc-control-bus-inventory-v1.json`, SHA-256
`77155222e2d8a705254e35c72a929f6cfe2a4f8739c95dc0a2bfaa9273a774c6`.
The analyzer's exact-stock rejection and structural assertions were executed
directly because the current system Python has no installed `pytest` module;
the main Rust product suite is independent and fully green.
