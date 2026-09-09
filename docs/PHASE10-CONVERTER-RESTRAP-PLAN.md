# Phase 10 converter restrap plan

Status: schematic-complete design boundary; no hardware change performed.

The official Line 6 P31-1 Main Rev A schematic proves that both converters run
in standalone I2S slave mode. Their rate inputs are direct ground straps, not
firmware-controlled nets. `CODEC_RESET` is driven by DSP DPI13, which allows a
clean restart after a rate change but cannot change a grounded mode input.

## Minimal fixed-rate changes

| State | CS4272 U8 M1 pin 12 | CS4272 U8 M0 pin 11 | CS4392 U9 M3 pin 7 | CS4392 U9 M2 pin 8 |
|---|---|---|---|---|
| Stock 48 kHz | low | low | low | low |
| 96 kHz | **high** | low | **high** | low |
| 192 kHz | **high** | **high** | **high** | **high** |

Therefore the minimum 96-kHz experiment changes only U8 pin 12 and U9 pin 7.
The pins must first be isolated from their direct ground traces and then pulled
to their own 3.3-V logic rail through a resistor. Do not drive an uncut ground
strap high. A fixed 96-kHz strap must only be used with the matched 96-kHz LPC
and SHARC images; stock 48-kHz firmware would then use the wrong converter
mode.

The preferred long-term modification is four independently controlled straps,
each with a defined low default, plus a hardware interlock that holds
`CODEC_RESET` asserted while the rate state changes. This permits 48/96/192
selection without reopening the case. GPIO selection is not yet authorized:
the exact spare 3.3-V outputs, boot state, series resistance, and reset ordering
must be proved from the schematic and live read-only GPIO state first.

The current preferred implementation is instead the two-line, boot-safe I2C
expander described in `PHASE10-DYNAMIC-RATE-BRIDGE.md`. Pairing equivalent mode
bits means four independent GPIOs are unnecessary.

## Safe ordering contract

1. Host stops audio and the firmware quiesces USB endpoints, LPC I2S service,
   SHARC SPORT/DMA, and PCG A.
2. Assert `CODEC_RESET` through its proven DPI13 owner.
3. Select the converter straps for the target rate.
4. Install the matching SHARC PCG and LPC USB geometry/rate image.
5. Restart clocks, release converter reset, then restart streams.
6. Require converter output, duplex cadence, xrun/error, and reported-rate
   acceptance before persisting the state.
7. Rollback performs the inverse sequence while reset is asserted.

The existing `96khz-dry-run-v1` payload remains explicitly non-flashable until
the physical implementation and this ordering are independently checked. The
192-kHz row remains deferred until 96-kHz sustained duplex and exact restoration
to stock hardware plus stock 48-kHz firmware both pass.

Authoritative source: `evidence/source/schematics/line6-amplifi-tt-p31-1-main-rev-a.pdf`,
sheet 6 `CODECS`, SHA-256
`80e4927e188a0ac4f02949aad9c33acd8926a328e44e71fa090ad37775a8e58e`.
The fail-closed machine form is
`evidence/derived/firmware/phase10/converter-restrap-v1.json`, SHA-256
`c9242e156b6420d3d61d3cb5914da10a8c4f818f97fc0f99b6f344e0764bbe87`.
