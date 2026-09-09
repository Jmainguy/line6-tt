# SD controller access to the proposed AHB state

2026-08-31. Local authoritative source: NXP UM10430 revision 3.1,
`evidence/reference/nxp/UM10430.txt` section 2.6 (lines 1620 onward),
Figure 7 and section 20.7.6.3–.5 (lines 26363 onward).

Section 2.6 specifies that all bus masters can access embedded memory.
Figure 7 explicitly includes SD/MMC among the masters and AHB SRAM among
the slaves for flashless parts. Section 20.7.6.3 describes the SD controller's
AHB master transfers. Section 20.7.6.4 requires 32-bit-aligned data buffers.

The proposed 512-byte sector buffer is 200020c8..200022c8, inside the
implemented first AHB bank and four-byte aligned. Thus this placement is
supported by the documented interconnect and alignment requirements. It is
not restricted to the stock buffer's local-SRAM bank.

The existing stock-instruction test `test_ahb_sd_descriptor.py` checks the
actual descriptor address, pointer and length for this buffer. Together these
establish documented reachability and software descriptor construction;
they do not establish successful physical transfers or concurrency behavior.
After a relocation boot, the first storage operation must be a read-only
full active-slot backup and comparison, before any relocated SD write test.

Runtime ownership remains conditional on the documented normal-path bounds.
Live idle, USB playback/capture/duplex, Bluetooth playback and before/after
SD-read snapshots have remained unchanged, but do not rule out transient or
dormant writers. No cache policy, MPU programming or SD-controller settings
are changed by the state-only candidate.
