# Phase 10 USB rate and channel feasibility

Status: exact stock transport constraints recovered; board clock and converter
support for 96/192 kHz is now proven, while the coherent firmware transition
remains unimplemented. No clock, descriptor, endpoint, DMA, or audio state was
changed for this analysis.

## Stock contract

Live descriptors and ALSA agree on one stereo playback stream and one stereo
capture stream: four-byte subslots, 24 significant bits, fixed 48 kHz, high-
speed microframe interval 1, and endpoint maximum packet size 56 bytes. The
LPC implementation independently fixes its nominal packet length at 48 bytes,
adjusts among 40/48/56 according to ring occupancy, creates four descriptors
with 56-byte buffer spacing, and gives each direction a 168-word ring. Its I2S
link moves one 32-bit word per slot; the SHARC PCG constants describe a 64-bit
frame consistent with two 32-bit slots.

At 8,000 microframes/second, this asynchronous stream reserves one frame above
the integer quotient: `(floor(rate/8000)+1) * channels * 4`. This reproduces
the stock 48-kHz maximum of 56 rather than merely its 48-byte average.
The implementation manifest intentionally evaluates only the two requested
targets. The 48-kHz row below is the rollback baseline, not a new target:

| Rate | Channels | Required packet | Fits unchanged 56-byte endpoint |
|---:|---:|---:|:---:|
| 48 kHz | 2 | 56 | yes, live-proven |
| 96 kHz | 2 | 104 | no |
| 192 kHz | 2 | 200 | no |

Rates 32, 44.1, 64, 88.2 and 176.4 kHz are explicitly outside this effort.
Extra-channel transport remains a separately documented hardware limitation,
not part of the alternate-rate implementation.

The corrected packed-SHARC audit narrows the clock question but removes one
apparent shortcut. SRC0 is configured for I2S and enabled; its input bus is
DAI PB11/PB12/PB15 and its output timing is PB13/PB19. However, an exhaustive
inventory finds no direct Group-B or Group-D consumer of `SRC0_DAT_OP` in main
PM or the packed program. SRC0 therefore cannot yet be treated as an active
USB-rate adapter. The 96/192-kHz design still needs the missing indirect data
route or a coherent converter/PCG/SPORT speed-mode transition.

## Consequence for custom firmware

Rates above 48 kHz or more than two channels cannot be obtained by editing only
the advertised USB descriptor. They require one coherent replacement spanning:

1. AudioControl/Streaming clock, channel and format descriptors;
2. endpoint maximum packet and the LPC context packet limit;
3. four DMA descriptors, their 56-byte buffer stride and backing allocation;
4. the 40/48/56-byte asynchronous length controller;
5. playback/capture ring sizes and storage;
6. LPC I2S slots/frame and callbacks; and
7. SHARC SPORT/PCG/SRU clocks and slot routing.

The physical outputs do not imply extra USB channels: current USB audio crosses
the LPC/SHARC boundary as one stereo serial frame, while output fanout occurs
inside or beyond the SHARC graph. SPORT0--4 share PCG-A clock/frame sync in the
recovered route, but shared timing is not evidence of independent sample data.
The NXP UM10430 contract narrows this further: each LPC1820 I2S block supports
mono or stereo audio, not TDM/multichannel framing. The SHA-pinned complete
direct-MMIO inventory has 45 references covering all non-reserved I2S0
registers used by the stock engine and zero I2S1 references. Therefore more
than two channels are not feasible through the existing USB-facing I2S0 path,
even if its USB descriptors, packets and rings are enlarged. A genuinely new
channel path would require a second physical LPC serial link, new pinmux and
driver code, SHARC routing, and independent converter paths. Static absence
does not prove I2S1 pins are physically unconnected, so that board-level
possibility remains separate rather than being silently called impossible.

`tools/phase10_lpc_channel_path_inventory.py` combines the exact peripheral
inventory with the pinned NXP manual and rejects either input if its SHA-256
changes. Its checked report is
`evidence/derived/firmware/phase10/lpc-channel-path-inventory-v1.json`.

`tools/phase10_usb_audio_feasibility.py` makes the packet/ring calculations
reproducible. Subsequent board evidence identifies the 24.576-MHz oscillator,
CS4272-CZZ and CS4392-KZZ; their pinned datasheets establish 256x/96-kHz and
128x/192-kHz modes. The next safe gate is resolving the converter-control path
and generating a complete 96-kHz rewrite manifest covering every descriptor,
packet, DMA/ring, I2S, SHARC/SPORT, converter and rate-query dependency. No
rate write is authorized before that manifest and its exact 48-kHz rollback
are independently verified.
