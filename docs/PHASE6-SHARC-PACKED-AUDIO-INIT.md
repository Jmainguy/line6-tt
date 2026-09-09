# Phase 6 packed SHARC audio initializer

Status: **runtime placement, entry, and physical external-clock direction
proven; live register state and board oscillator identity open.**

Image 4 stream 0, block 72 is an `INIT_L32` record at `0x300000` with 2,715
32-bit words. Its 10,860-byte body is also an exact paired packing of 1,810
SHARC L48 instructions. `tools/sharc_packed_audio_init.py` unpacks that stream
with the already tested CCES L48 packing rule and pins this ordered sequence:

The main SHARC program first directly calls the packed SRU initializer at
`0x90915 -> 0x200026` (logical index 38). It later directly calls PM address
`0x200000` at `0x8cc37`.
It then loads `R8=12,288,000` and `R4=48,000` at `0x8cc3a..0x8cc3b`
before directly calling `0x200216` at `0x8cc3c`. The second target is exactly
`0x200000 + 534`, and logical packed instruction 534 is the start of the
matching clock/transport entry. This exact address/index agreement proves
that the unpacked logical program is installed at PM base `0x200000` and
entered during normal initialization. The loader mechanism that maps the
`INIT_L32` containers into that PM image is not yet named, but runtime
placement and reachability no longer depend on an inference.

The two supplied values also have the exact relationship
`12,288,000 / 48,000 = 256`. They are strong master-clock/sample-rate
arguments to the packed entry; the current static decoder pins the values and
their registers.

## Executable PCG B rate calculation

Packed instruction 534 swaps the arguments so `R4=12,288,000` and
`R8=48,000`, then instruction 535 calls `0x8c86b`. The expanded compute-field
decoder proves that helper converts the denominator to float, seeds its
reciprocal, performs the Newton multiplications, converts the numerator,
multiplies, converts the quotient back to an integer, and checks the remainder.
For these exactly divisible inputs it returns `R0=256`.

Instructions 538..550 consume that quotient and program PCG B:

| Register/state | Exact value |
| --- | ---: |
| `PCG_CTLB0` before the following enable call | `0x00000100` |
| `PCG_CTLB0` after `0x8cf01` enables clock and FS | `0xc0000100` |
| `PCG_CTLB1` | `0xc0200004` |
| `PCG_PW1` at packed-entry return | `0x00800000` |
| frame-sync divisor | 256 |
| clock divisor | 4 |
| serial clocks per frame | 64 |
| frame phase / pulse width | 2 / 128 input clocks |

Main code calls the PCG-B disable helper at `0x8cc34`, the two packed entries,
then the PCG-B enable helper at `0x8cc43`; its startup owner is directly called
at `0x90918`. This is an executable, parameterized 48-kHz PCG-B initializer,
not merely a literal table. It is temporary in stock startup: the later direct
call at `0x9093c` enters packed index 1671, whose index 1743 call zeros every
PCG and whose index 1746 call configures PCG A. The next call at `0x9093f`
enters packed index 1767 and does not restore PCG B.

It is therefore evidence of reusable clock construction, not the final active
audio clock or an authorized alternate-rate setter:
`PCG_CTLB1` selects `PCG_EXTB_I`, while this bounded sequence does not rewrite
the `SRU_CLK4[9:5]` producer for that input, and later startup routines can
change shared PCG state. Both the alternate clock family and coordinated USB,
SPORT, converter and S/PDIF transitions still require proof.

| Packed logical index | Target | Static role |
| ---: | ---: | --- |
| 1743 | `0x8e63c` | parent that calls SRU-low and PCG-zero routines |
| 1746 | `0x8cf17` | constant PCG A configuration |
| 1749 | `0x8cf26` | SRC0 I2S configuration and enable |
| 1752 | `0x8cc7a` | active PCG-A-to-SPORT SRU routes |

The SRC0 routine first writes `SRCCTL0 = 0x404`, selecting I2S input and I2S
output for SRC0, then writes `0x8404`, setting SRC0 enable. The main-program
reset parent has direct delayed control transfers to the SRU-low routine and
the ten-register PCG-zero routine. `M5` is initialized to zero in both startup
register-initialization paths and has no decoded assignment before these PCG
writes, pinning the zero value used by the reset sequence.

## Packed PCG external-clock route

The earlier apparent clock contradiction was a decoder-coverage error. The
main-program scan did not include the packed L48 instructions themselves. In
that packed program, logical instructions 300 and 307 load mask
`0xffffffe0` and selector `13`; instructions 311..314 read `SRU_CLK4`, clear
its low five-bit `PCG_EXTA_I` field, merge selector 13, and write it back. The
ADSP-214xx SRU source table identifies selector 13 as `DAI_PB14_O`.

The same executable entry also establishes the pin's direction. Logical
instructions 137, 141, 145, 149 and 153 load the five six-bit clear masks for
`SRU_PBEN2`; instructions 172..186 apply them to PB11 through PB15. Selector
zero is `LOW`, so every affected pin's output buffer is disabled and the
physical pin is an input. The complete packed-program access inventory finds
only one later `SRU_PBEN2` write, at 369..372, and its mask plus `BCLR 12`
touch only PB13. PB14 therefore remains a physical input after this initializer.

## Recovered serial-audio graph

A known-bit abstract interpreter now follows the complete straight-line packed
SRU initializer from logical index 38 through its return at 495. It records only
bits made constant by the code, leaving untouched fields unknown. The recovered
routes establish these clocked serial buses:

| Destination | Constant source |
| --- | --- |
| `SRC0_DAT_IP_I` | `DAI_PB11_O` |
| `SRC0_CLK_IP_I` | `DAI_PB12_O` |
| `SRC0_FS_IP_I` | `DAI_PB15_O` |
| `SRC0_CLK_OP_I` | `PCG_CLKA_O` initially; `DAI_PB13_O` after packed entry 0 |
| `SRC0_FS_OP_I` | `PCG_FSA_O` initially; `DAI_PB19_O` after packed entry 0 |
| `SPORT0..4_CLK_I` | `PCG_CLKA_O` |
| `SPORT0..4_FS_I` | `PCG_FSA_O` |

The same initializer routes `PCG_CLKA_O -> DAI_PB13_I` and
`PCG_FSA_O -> DAI_PB19_I`. Packed entry 0 then consumes `DAI_PB13_O` and
`DAI_PB19_O` as SRC0 output timing and as the S/PDIF transmitter clock/frame
sync. It also selects `DAI_PB14_O` as `DIT_HFCLK_I` and routes
`SPORT4_DB_O -> DIT_DAT_I`.

The PBEN inventory now covers all four Group-F registers, not only PBEN2.
Exactly 54 direct PBEN accesses occur in the complete 1,810-instruction packed
program, at logical indexes 138--381; none occurs after 381. The known-bit
interpreter reaches the directly called initializer's return at index 495 with
all thirty fields in each of `SRU_PBEN0..3` known LOW. The initialized main PM
contains no direct access to addresses `0x2478..0x247b`. Consequently there is
no direct physical pin-buffer enable anywhere in either recovered program.
This is exact code-level topology, but it does not exclude arithmetic synthesis
of a PBEN address followed by an indirect peripheral write, nor a separate
electrical driver beyond the SHARC.

The useful negative result is equally important: the exhaustive direct-access
inventory over main PM and all 1,810 packed instructions finds no constant SRU
consumer for `SRC0_DAT_OP`. SRC0 is configured and enabled, and its input bus
and both timing domains are known, but static evidence does not yet prove where
its converted sample data is consumed; an indirect/table-driven write remains
possible.

The internally coherent packaged sequence therefore:

- the reset routine writes zero to `PCG_SYNC1`;
- the constant PCG A routine selects `PCG_EXTA_I` for clock and frame sync;
- the packed program routes `DAI_PB14_O` into `PCG_EXTA_I` through
  `SRU_CLK4`;
- `SRU_PBEN2.DAI_PB14_PBEN_I` is held low, proving that signal arrives from
  outside the SHARC rather than being driven by it;
- the exhaustive direct-address inventory leaves all four PBEN registers low
  and finds no later direct enable in packed or main PM;
- PCG A divides that external clock by 512 for frame sync.

This closes the SHARC direction, route, and execution contradictions but not
the board-component/frequency gate. The component driving physical DAI pin 14
is not yet identified. The PCG-A code shape predicts 24.576 MHz for 48 kHz
operation, but the source frequency must not be inferred from the required
result.

## Smallest decisive live readback

The minimum SHARC register set that confirms the effective PCG A state is:

- `PCG_CTLA0` (`0x24c0`)
- `PCG_CTLA1` (`0x24c1`)
- `PCG_SYNC1` (`0x24c5`)
- `SRU_CLK4` (`0x2434`, statically predicted low field `13`)

The next route page should add `PCG_CTLB0/1`, `SRCCTL0`, `SRCRAT0`, and the
effective live values of the now statically decoded SRU registers. This must be implemented as
a fixed, named, read-only SHARC diagnostic response—not an arbitrary address
reader—and exposed through the existing Linux USB bridge. No device access was
used in this audit.
