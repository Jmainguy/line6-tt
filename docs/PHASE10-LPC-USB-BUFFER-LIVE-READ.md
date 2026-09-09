# Phase 10 LPC USB buffer live-read gate

The two proposed USB buffer gaps were read three complete times while the stock
TT simultaneously played and captured stereo 48-kHz `S32_LE` audio. All three
896-byte acquisitions of each range were byte-identical. The loader and the
RAM-only reader remained fault-free, stopped cleanly, and the TT retained its
stock stereo duplex topology without a reboot.

| Candidate gap | Three-round SHA-256 | Result |
| --- | --- | --- |
| `0x2000d480..0x2000d800` | `a47673ef06b84e06ad1fdb2aca8f9c2a25cc79249dde6faf4967cf5f8954fb2e` | Stable during duplex audio |
| `0x2000d880..0x2000dc00` | `04249ea71c658d7ea17feb25bb2932bd373d64e02287d5dbd6d1e946bb76b9d3` | Stable during duplex audio |

The contents were nonzero, so this result is deliberately described as
runtime-inactivity evidence rather than unused-memory proof. It authorizes the
next bounded gate only: journal the exact original bytes of the smaller 96-kHz
subranges, write a volatile sentinel, detect interference, restore every byte,
and verify the restoration. It does not authorize descriptor redirection,
persistent firmware, 96-kHz operation, or the 192-kHz candidate.

The complete machine-readable record is
`evidence/acquisitions/phase10-20260909-usb-gap-live-read/report.json`.
