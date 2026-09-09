# Phase 10 bidirectional volatile-agent transport

Full USB tone editing and preset upload require host-to-agent data. The installed
v1 loader supports agent image upload plus command replies, but active-agent
commands themselves are IN-only. Loader v2 adds exactly one operation:

```text
bRequest  = 0x69
bmRequestType = 0x40 (vendor/device OUT)
wValue    = 0x0038 (agent command OUT)
wIndex    = agent command ID
wLength   = 0..64
data      = bounded agent payload
```

The loader claims this request only while a hash-verified agent is active and
the length is at most one EP0 packet. Wrong direction, oversize, inactive, and
unknown requests fall through unclaimed. Payloads are passed only to the active
agent's existing `(mailbox, command, data, length)` entry ABI. No host pointer
is accepted. Existing request `0x68`, request-1 version, loader upload/start/
status/stop, update bridge, state layout, volatile-agent window and ABI version
remain unchanged.

Loader info word 7 advertises feature bit 0 for command OUT. The Rust client
refuses to transmit unless that bit is present and the caller supplies the
explicit `--confirm-volatile-write` gate. Thus the current installed v1 loader
fails closed rather than interpreting a v2 payload.

## Deterministic candidate

- standalone loader: 880 bytes, SHA-256
  `2d6d8985f7497cad86ff81ec8c74b1ae8aa05fe8972e2a8d3862ad416e66e7e1`;
- permanent combined payload: 2,272 bytes, 56 bytes larger than v1.1;
- remaining near-SRAM headroom: 1,028 bytes;
- permanent state: unchanged at 604 bytes;
- complete decoded MainCode SHA-256:
  `a759dfbadb81adc5fda7cf160ef77770d964dc16b7c1c1973f19a35f3a0cde97`;
- packaged TMF SHA-256:
  `4c5e279573e3b6c7b9791a4b6ac8def2eb2ef399542f9582da306c4e1ad162c7`.

Two independent ARM builds are byte-identical. The C host test proves exact
payload delivery and all negative gates. Rust tests prove feature negotiation
and refusal against v1.

Installation update (2026-09-07): a fresh physical bridge backup proved the
running image exactly equals known loader v1.1 SHA-256 `65f5159f...6fff`.
The common pre-loader construction base `4dea73f7...abf` is therefore not the
installed rollback image; the physical v1.1 envelope is preserved separately
at SHA-256 `f23f3253...0126`. The verified v2 envelope staged with readback at
`63aec092...db50`, then committed and was physically reread at the same hash.
Firmware still reported 2.61 and the executing loader correctly remained v1
with feature word zero because no reboot had occurred. Boot-time v2 identity,
audio stability, agent OUT, and rollback are still pending one normal restart.
`tools/validate_phase10_librarian_boot.py` packages the post-reboot read-only
gate. It hash-checks the committed envelope and v16 image before USB, requires
the booted v2 feature bit with clean cold state, loads exact-hash v16, reads
preset-zero metadata, acquires and independently verifies all 100 objects,
decodes every object under the pinned symbol map plus hierarchy validator,
then retires/stops v16 and requires a clean loader state. It writes a complete command
transcript even on failure and never enables replay or a librarian mutation.

Live update (2026-09-07): v2 cold-booted with feature bit 0 and a clean loader
state. The final asynchronous v16 librarian agent acquired and verified all 100
working presets, then retired its worker and stopped cleanly at generation 6.
The v14 synchronous timeout and v15 incomplete-metadata experiments were
contained without a persistent fault; v16 is the accepted read-only adapter.

`tools/verify_phase10_loader_v2_installation.py` independently prevents the
common construction base from being confused with an installed rollback. It
validates both physical envelopes and their inner images, requires the
preinstall payload to equal the known v1.1 build byte-for-byte, requires the
postcommit payload to equal the regenerated v2 candidate, and pins all four
hashes. This verifier passes before the first v2 boot.

The fail-closed installation audit is implemented by
`tools/verify_phase10_agent_loader_candidate.py`. It rebuilds the decoded image
from the pinned rollback image plus the two identical loader builds and demands
exact byte equality. It then independently repackages the pinned stock TMF and
again demands exact byte equality. This avoids a false offset-based diff caused
by the intentional 608-byte third-element extension. The verified writable
runtime extents are only the existing four-byte dispatcher hook,
`0x1001731c..0x10018000` for loader code/zero fill, and
`0x200020a4..0x20002300` for loader state. The volatile agent window begins at
`0x20002400` and remains disjoint.

Artifacts are under
`evidence/derived/firmware/phase10/agent-loader-v2-candidate/`; the exact
pre-patch rollback image is included there.
