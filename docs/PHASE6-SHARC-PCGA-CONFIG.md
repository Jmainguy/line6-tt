# Phase 6 SHARC PCG A configuration

Status: **constant configuration and external-pin direction proven; active
frequency/readback open.**

The pinned SHARC image contains one adjacent constant-write sequence:

| Instruction | Register | Value |
| --- | --- | ---: |
| `0x8cf1d` | `PCG_CTLA1` | `0xc0400008` |
| `0x8cf1f` | `PCG_PW1` | `0x01000100` |
| `0x8cf21` | `PCG_CTLA0` | `0xc0000200` |

Using the ADSP-214xx PCG field definitions, these values give:

- clock divisor 8;
- frame-sync divisor 512;
- 64 serial-clock periods per frame;
- frame-sync phase 4 input clocks, exactly half of one divided serial-clock
  period;
- PCG A frame-sync pulse width 256 input clocks;
- both clock and frame-sync enable bits set in the final control write.
- both source selectors choose the routed `PCG_EXTA_I` source rather than
  `CLKIN`; `PCG_SYNC1` can override either selection with PCLK. The packed
  initializer proves that `SRU_CLK4` routes selector 13, `DAI_PB14_O`, into
  `PCG_EXTA_I`. Main-program calls to exact packed logical indexes prove that
  initializer's runtime PM placement and entry. That same entry sets
  `SRU_PBEN2.DAI_PB14_PBEN_I` to `LOW` and never later enables PB14, proving
  physical pin 14 is an input to the SHARC. The board component and frequency
  driving it remain unproven.

The 64-bit frame and half-clock phase are consistent with a stereo serial-audio
format using two 32-bit slots. This aligns with the independently observed USB
container shape, but alignment is not identity: it does not prove that PCG A
clocks the USB path or a particular converter.

The sample rate cannot be derived from PCG A until the effective DAI-PB14
clock frequency and live register state are established. If the input were
24.576 MHz, division by 512 would produce 48 kHz, but that is explicitly a
conditional calculation, not current-state evidence. Separately, the active
main initializer supplies exact values 12,288,000 and 48,000 to packed entry
534; their ratio is 256 and provides a second, executable clock-domain lead.

`tools/sharc_pcga_config.py` pins the sequence and derives these fields;
`tests/test_sharc_pcga_config.py` covers the exact image hash, instructions,
values and arithmetic. No device access or write was performed.
