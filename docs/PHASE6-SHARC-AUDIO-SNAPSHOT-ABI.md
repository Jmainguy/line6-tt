# Fixed SHARC audio-clock snapshot ABI

2026-08-31. This is a host-side ABI and producer design boundary. It is not
installed firmware and no DSP or device register was read or written here.

## Purpose

The smallest readback that resolves the current clock-routing contradiction is
four fixed ADSP-21489 IOP registers:

| Response field | IOP address | Question answered |
| --- | ---: | --- |
| `pcg_ctla0` | `0x24c0` | Is PCG-A enabled and with which frame phase? |
| `pcg_ctla1` | `0x24c1` | Which input and clock divider does PCG-A select? |
| `pcg_sync1` | `0x24c5` | What synchronization source is configured? |
| `sru_clk4` | `0x2434` | What is actually routed to `PCG_EXTA_I`? |

The pinned startup program writes `PCG_CTLA0=0xc0000200` and
`PCG_CTLA1=0xc0400008`. Corrected packed-program coverage also proves an
`SRU_CLK4` read/modify/write that selects `DAI_PB14_O` for `PCG_EXTA_I`.
Exact main-program calls into packed PM indexes now prove startup execution.
A known-state live snapshot is still required to confirm the resulting
registers and `PCG_SYNC1` before any clock, sample-rate, or output-routing
write.

## USB response

Request `0x69`, command `0x2f`, index zero, device-to-host, phase one and
length exactly 24 returns:

```
offset  size  value
0       4     ASCII "SRU1"
4       4     little-endian register count 4
8       4     PCG_CTLA0
12      4     PCG_CTLA1
16      4     PCG_SYNC1
20      4     SRU_CLK4
```

The host supplies no address, count, or selector. `src/bridge.rs` rejects a
wrong signature, count, short response, or trailing response. The CLI command
is `line6-tt sharc-audio-snapshot` and prints each fixed name and address.

## Producer gate

The LPC cannot directly dereference these SHARC IOP addresses. Command `0x2f`
must remain absent from packaged firmware until one of these bounded producer
paths is proved:

1. a fixed SHARC diagnostic request whose peer handler reads exactly these
   four IOP registers and returns an owned 16-byte payload; or
2. a fixed SHARC-to-LPC mailbox with proved address, publication ordering,
   lifetime, and read coherency.

The existing LPC scalar-property reader is not a substitute: these are IOP
registers, not catalog properties. The current offline request/reply machinery
also lacks completed global request-ID ownership and producer exclusion.
Consequently the new Rust client is intentionally ahead of the firmware and
will fail closed against the currently installed image.

Static transport tracing now favors producer path 1. The packed startup
program registers `0x8cfff` as the SPIB inbound parser and `0x8d120` as the
SPI outbound/service callback. Their paired helpers track official IISPIB
(`0x2880`) and IISPI (`0x1080`) DMA-address registers over separately bounded
128-byte regions. The remaining gate is the exact inbound request field and
outbound publication sequence, not discovery of transport storage.

The SPIB interrupt-to-parser edge is now exact. Handler `0x8ce67` reads
`IISPIB` (`0x2880`), then reads callback slot `0xb339a` and context slot
`0xb339b`. It reloads `I12` from the callback slot and performs the delayed
indirect dispatch at `0x8ce7b`. Packed startup loads `0x8cfff` and calls setter
`0x8ce88`, which writes those same callback/context slots. Thus `0x8cfff` is
the actual registered SPIB callback, not merely an unconnected code pointer.
The packed context comes from the local startup object path; its final runtime
DM address and the parser's complete-frame consumer remain unresolved.

The parser's state access is now inventoried mechanically rather than inferred
from isolated instructions. Its entry copies callback `R4` through `R15` to
`I1`, copies callback `R8` to `I3`, and then executes
`I2=MODIFY(I1,5)`: the state base is therefore exactly `context+5`. A combined
Type6a instruction reads `R13=DM(I2,M5)` while extracting incoming `R12[23:16]`
to `R4`; that byte is deposited into the assembled header word `R9`. In the
candidate edge it reads state words `+19`
and `+16`, computes `state[16]-3`, writes the contemporaneous value back to
`state[19]` while performing unsigned `COMPU(...,R11)`, and takes GE to
`0x8d0bc`.  That destination writes `R11` to `DM(I4,+5)` before calling the
connected consumer chain.  Startup passes the same `DM(I5,+4)` context to both
registered inbound and outbound callbacks.  This establishes a shared
transport object and an exact candidate publication edge, but does not yet
establish that the signed header-byte delta in `R11` is a completed byte count
or that no other producer owns
the object.  The artifact therefore labels the edge `candidate only`.

The cursor and node-ownership portions are no longer generic hypotheses.
Normalizing the parser's `state=context+5` accesses shows that inbound
`state+12` is shared `context+17`. The outbound service subtracts
`context+14` from `context+17`, sign-extends the low byte, and later advances
`context+14`; these are paired produced/consumed sequence cursors. Helper
`0x8e189` takes a list head in `R4`, loads its first link, detects the empty
sentinel, unlinks the nonempty node in both directions, clears its link, and
returns the removed node (or zero). Immediately before `0x8d0bc`, the parser
calls this helper; the returned node becomes `I4`, its old cursor is
decremented, and only then is `R11` written to node word `+5`. This proves
exclusive node acquisition and publication ordering. The remaining unknown is
the application-level meaning of the sequence delta and the exact reply path,
not whether the published record is an owned queue node.

## Evidence and verification

- Register ownership and startup values:
  `PHASE6-SHARC-PCGA-CONFIG.md`, `PHASE6-SHARC-SRU-ROUTES.md`, and
  `PHASE6-SHARC-PACKED-AUDIO-INIT.md`.
- Host parser regression:
  `bridge::tests::sharc_audio_snapshot_is_fixed_named_and_exact`.
- Focused Rust test and strict Clippy pass on 2026-08-31.
- Repository-wide `cargo fmt --check` is presently blocked by pre-existing
  formatting drift in `callback_dump.rs`, `service_dump.rs`, and unrelated
  sections of `main.rs`; those files were not mechanically rewritten here.

Next: prove the SHARC request interception/reply producer or a coherent fixed
mailbox. Only then add the command to the MainCode bridge, package it, and ask
for one normal-boot live validation.
