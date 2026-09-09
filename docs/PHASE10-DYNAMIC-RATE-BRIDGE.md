# Phase 10 dynamic 48/96/192-kHz rate bridge

Status: evidence-backed design candidate; not installed and not authorized for
hardware mutation.

The least invasive reusable control source is the LPC1820's existing I2C0 bus,
available on schematic test points `TP_SCL` and `TP_SDA`. A small TCA9536
four-bit I2C expander at 3.3 V can supply the two paired converter-rate controls
without consuming the Bluetooth UART, front-panel signals, or DSP debug pins.
The fixed 7-bit address is `0x41`; the bounded live address-only probe received
the documented `SLA+W NACK` state and independently restored the exact stock
I2C0 baseline. See `PHASE10-I2C0-ADDRESS-PROBE.md`.

## Boot-safe electrical state

The TCA9536 powers up with every port configured as an input and an internal
100-kohm-typical pull-up. Each used output therefore needs an external 10-kohm
pulldown. The divider holds the rate line near 0.3 V during boot, preserving the
stock 48-kHz state even if the expander is absent, reset, or firmware never
configures it. Each converter pin must be disconnected from its original direct
ground trace before connection; an output must never contend with that ground.

Use P0 for the paired double-speed line (`U8 M1` + `U9 M3`) and P1 for the
paired quad-speed line (`U8 M0` + `U9 M2`):

| Rate | P0 | P1 | Output register bits 1:0 |
|---:|---:|---:|---:|
| 48 kHz | 0 | 0 | `00` |
| 96 kHz | 1 | 0 | `01` |
| 192 kHz | 1 | 1 | `11` |

`10` is prohibited. P2 and P3 remain unused inputs.

## Fail-closed register sequence

While USB/I2S/SPORT/PCG are quiesced and `CODEC_RESET` is asserted:

1. Write output register `01h` with `00h`, `01h`, or `03h` before changing pin
   direction.
2. Write special-function register `50h = 40h` to disable internal port
   pull-ups; the external pulldowns remain authoritative.
3. Write configuration register `03h = FCh`, making only P0/P1 outputs.
4. Read input register `00h`; bits 1:0 must exactly equal the requested state.
5. Install the matching LPC/SHARC clock and USB geometry, restart clocks, and
   only then release `CODEC_RESET`.

Any failed transaction or readback leaves/asserts reset, returns P0/P1 to
`00`, and restores the exact stock 48-kHz firmware state. Firmware must reject
an observed `10` state. A hardware watchdog/default-low state means a crashed
or absent rate agent returns to 48-kHz straps on the next power cycle.

Primary sources:

- Line 6 P31-1 Main Rev A schematic, sheets 2/3/6, SHA-256
  `80e4927e188a0ac4f02949aad9c33acd8926a328e44e71fa090ad37775a8e58e`.
- TI TCA9536 datasheet SCPS275A, SHA-256
  `96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87`.

`firmware/phase10-rate-control-core.{c,h}` now implements the offline atomic
state machine. Its host test injects a one-shot failure at every forward stage,
requires exact restoration to the previous 48-kHz bridge/rate/reset/resume
state, proves failed quiescence cannot touch reset/straps/clocks, and proves a
second rollback fault is surfaced as `TT_RATE_ROLLBACK_FAILED`. The core accepts
only 48/96/192 kHz and never emits the prohibited bridge state.

`firmware/phase10-tca9536-bridge.{c,h}` binds that callback to the exact
TCA9536 register protocol. It preloads output `01h`, disables pull-ups through
`50h`, configures only P0/P1 through `03h`, and verifies physical pin state
through input `00h`. A target failure immediately attempts the same complete
sequence for the last committed state; recovery failure remains separately
latched. Strict host tests inject failure at every transaction. The integrated
rate/bridge test proves 48 -> 96 -> 192, exact 192 -> 96 rollback after a clock
installation failure, and rejection of excluded 64-kHz requests before I2C or
clock mutation.

`firmware/phase10-lpc-i2c0.{c,h}` supplies the concrete LPC1820 register
transport beneath that callback. It implements bounded register write and
single-byte register read transactions using the documented
`08/18/28/10/40/58` controller states, 100-kHz timing, and the live-proven
normal-mode ownership precondition. Every transaction journals and verifies
SFSI2C0, CONSET, DAT, SCLH and SCLL. A precondition rejection performs no
cleanup mutation; a failure after controller activation does perform exact
cleanup. It compiles warning-free for both Cortex-M3 and the host. Live TCA
register transactions remain gated on physical installation.

The corrected LPC18xx peripheral map finds no direct initialized image-0 I2C0
register references. Addresses `0x400A0000..0x400A0fff` belong to MCPWM;
I2C0 begins at `0x400A1000`. A deterministic read-only RAM agent established
that I2C0 is idle but disabled, its pin input receivers are disabled, and its
base/branch clocks remain present. The subsequent serialized address probe
captured and restored pin, timing, DAT, and controller state; address `0x41`
NACKed. The collision, controller-transport, TCA protocol and offline atomic
rollback gates now pass. No alternate-rate flashing occurs before the bridge
is physically installed and verified at stock 48 kHz.

The exact package, pinout, passives, isolation checks and stock-only first-power
procedure are frozen in `PHASE10-RATE-BRIDGE-INSTALL-GATE.md` and its
SHA-pinned machine-readable manifest. This removes board-side ambiguity but
does not substitute for the physical continuity, voltage and audio checks.
