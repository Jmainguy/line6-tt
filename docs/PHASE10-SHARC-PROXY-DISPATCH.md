# Phase 10 SHARC application-proxy dispatcher

This note closes the peer-side dispatch gap for the stock TT 2.61 LPC-to-SHARC
application proxy. The dispatcher recovery is static evidence from initialized
image 4; its one read-only sample-rate prediction was subsequently confirmed on
the attached TT.

## Transport ownership

SHARC startup at `0x8f23e..0x8f245` passes two 512-word sizes, stream object
`0xb3322`, application object `0xb7bb2`, and literal `0x2fe506` to EventManager
constructor `0x8dab0`. The `0xb3322` object is the stream previously traced to
the registered SPIB receive path. This connects the EventManager callback at
`0x8f25e` to the LPC/SHARC transport rather than merely associating it by a
nearby source filename.

## Exact request header

After a complete message has been delivered, `0x8f291` loads its first word.
The dispatcher then:

- logically shifts it right 24 bits at `0x8f292` to obtain the one-based
  operation;
- decrements that operation and bounds it unsigned against 34;
- extracts bits 0..23 at `0x8f296` as the payload-word count;
- indexes initialized table `0xb7315..0xb7336`, or takes generic path
  `0x8f29c` for operations above 34.

This is an exact match for the independently recovered LPC request builder:
`operation << 24 | payload_word_count`, followed by the request identifier and
payload words. It is the SHARC application operation dispatcher that earlier
analysis had not yet connected.

The 34 initialized entries map operations 1..15 to distinct handlers,
operations 16..23 to the generic path, 24 and 25 to distinct handlers,
26..31 to the generic path, and 32..34 to `0x8f4ac`, `0x8f4c3`, and
`0x8f4fd`. Operations above 34 also take the generic path. A generic target is
not by itself proof of rejection; it may forward or construct a standard
error reply.

## Operation `0x20`: bounded system query

Operation 32 enters `0x8f4ac`. Its first payload word is decremented, compared
unsigned with 12, and dispatched through initialized table
`0xb7337..0xb7342`. Queries 1, 2, 3, and 12 have dedicated targets; queries
4..11 reach the common `0x8f512` path.

Query 3 targets `0x8f518`, whose exact instruction loads literal `0xbb80`
(`48000`) before branching into the shared response construction. Therefore
the predicted read request is:

| Word | Value | Meaning |
|---|---:|---|
| 0 | `0x20000001` | operation `0x20`, one payload word |
| 1 | nonzero allocated ID | stock reply correlation |
| 2 | `0x00000003` | system-query selector 3 |

The predicted successful reply uses the already recovered reply grammar:
request ID, nonnegative payload-word count, then one word `48000`.

This proves a stock sample-rate **query** returning 48 kHz. It does not prove a
rate setter, converter support for 44.1 kHz, or the safety of changing any
clock. The next live step must use the stock request-ID allocator and reply
worker, be read-only and time-bounded, and verify that the returned ID/count/
value exactly match the prediction without altering DSP state.

## Live read-only confirmation

A dedicated `P8S1` agent reused the live-proven Phase 8 request-ID partition,
frame-owner exclusion, connection checks, stock worker kick, bounded scalar
reply interception, and byte-exact transient-patch restoration. It admits only
one request: operation `0x20`, query 3. It has no DSP write command.

The 3,740-byte agent was built twice byte-identically at SHA-256
`c2f7ed0e045c2a012bcc48f5e160a158d417dbd64ea0c94bb37c64205cc61e32`
with no relocations. ARM emulation proved exact 12-byte publication, one stock
worker kick, high-bit ID correlation, a 48000 reply, wrong-selector rejection,
and restoration behavior.

Live generation 3 then prepared request ID `0x80000000`, published exactly 12
bytes, and completed at phase 3 with error zero and value `0x0000bb80`. STOP
restored the hooks and near image; generation 4 reported loader state/error/
fault all zero. USB remained enumerated and ALSA retained the TT audio card.
The transcript is `sample-rate-query-live.txt`.

### Bounded selector follow-up

Before extending the agent to repeated 12-byte requests, linked ARM emulation
found that the frame-owner completion helper still assumed every admitted
frame was 16 bytes. A successful 12-byte query (and the existing 408-byte
bounded frame path) could therefore poison subsequent ownership even though a
single query completed. Completion now takes the exact admitted size; the old
16-byte entry point remains as a compatibility wrapper. Focused tests cover 12,
16, and 408-byte completion plus size mismatch rejection.

The corrected `P8Q1` agent admits only the four statically distinct operation-
32 selectors, maps them from host selectors 0..3, and rejects every other
value. Its 3,776-byte binary has no relocations and builds byte-identically at
SHA-256
`711f55aab8fe73dde5b1ff792074f7cb9e725e0ac8229e15bb2c656854cc3541`.
Linked ARM emulation proved four sequential publications with distinct high-
bit IDs, correlated replies, rejection, and STOP restoration before the live
run.

Live generation 5 produced:

| SHARC query | Request ID | Result |
|---:|---:|---|
| 3 | `0x80000000` | `0x0000bb80` = 48000 |
| 1 | `0x80000001` | `0x0000005d` = 93 |
| 2 | `0x80000002` | `0x41d75b88` = binary32 `26.919692993164062` |
| 12 | `0x80000003` | expired without a reply |

Query 12 was sent exactly once and was not retransmitted. The timeout narrows
its static call through `0x8de67`: it is not an immediate bounded scalar under
the proven reply lifecycle, so it is excluded from further live probing.
Values 93 and `0x41d75b88` remain unnamed; assigning units from their values
alone would be speculation. STOP advanced the loader to generation 6 with
state/error/fault zero, and both USB and the ALSA TT card remained present. The
full transcript is `system-query-live.txt`.

## Operations `0x21` and `0x22`

Operation 33 (`0x21`) is not a generic rate setter. Its handler at `0x8f4c3`
accepts selector shapes `0x80`, `0x81`, `0x82`, and `13`. Selector `0x81`
calls `0x8cbe6`, which read-modify-writes `DITCTL` at DM peripheral address
`0x24a0` with `BSET` bit 0. Selectors `0x80` and `0x82` reach the paired
`0x8cbed` helper, which uses `BCLR` bit 0. Selector 13 instead reaches
`0x9050c`. It is therefore a **mixed** control multiplexer, not solely a
digital-transmitter path.

The selector-13 branch loads one payload-derived word into `R4`. Entry
`0x9050c` preserves that word unchanged in `R15` and writes it to global DM
`0xb7c91`. The initialized word at that address is `0x42f00000`, IEEE-754
binary32 `120.0`; the rest of the routine enters a larger internal fan-out
path. Global tempo/BPM is the strongest application interpretation of a
floating default 120.0, and it agrees with the TT preset format's global tempo
field, but the image contains no symbol that makes the name definitive. The
proven statement is narrower: selector 13 updates a cached 32-bit scalar whose
initialized value is float 120.0. It neither accesses a clock register nor
supplies evidence for a sample-rate setter.

The LPC vtable method at `0x100827ec` constructs operation 33 with a one-word
selector followed by caller-supplied data. Operation 34 (`0x22`) is built by
LPC method `0x10082646` with one zero payload word during startup. Its SHARC
handler begins at `0x8f4fd`, consults state at `0xb40de`, and performs indirect
callback dispatch. Its semantics remain unresolved; its proximity to the
query handler is not evidence that it changes sample rate.

A separate SHA-pinned scan follows bounded narrow-Thumb
`object -> vtable -> slot -> BLX` chains across both initialized LPC load
elements. It finds exactly one call to tail slot `+0x48` at
`0x100832ac..0x100832b4`, inside startup function `0x10083282`. That function
allocates and registers a request ID, sends operation 34, waits for its reply,
and fails DSP-interface initialization if the exchange fails. No matching
stock call reaches operation-33 slot `+0x58` or operation-32 slot `+0x5c`.
Thus operation 34 is an initialization exchange; operations 32/33 remain
available protocol machinery but are not invoked by this stock LPC image.

## Reproducibility

`tools/sharc_proxy_dispatch.py` pins the image-4 SHA, instruction semantics,
both initialized tables, construction arguments, selector bounds, query-3
target, and literal. Its checked-in result is
`evidence/derived/firmware/phase10/sharc-proxy-dispatch-v1.json`, SHA-256
`cdeb354618f93bebe14deef7a6435858d0c69949528f0e072b63db5a277507e1`.
`tests/test_sharc_proxy_dispatch.py` also rejects a modified source image. The
instruction meanings used to distinguish the operation-33 bit tests and
`DITCTL` updates are checked against Analog Devices' ADSP-214xx SHARC
Programming and Hardware References. `tools/sharc_proxy_tail.py`, its focused
tests, and `sharc-proxy-tail-v1.json` separately pin the operation-33 selector
branches, both `DITCTL` helpers, selector 13's scalar-cache entry, and the
bounded operation-34 state exchange;
the latter JSON hashes to
`ecc0cb938d1d108501313088f898a3c28c77508c11eb66faafb24d26f1d66e29`.
`tools/lpc_proxy_vtable_calls.py` and its tests reproduce the LPC tail-slot
coverage in `lpc-proxy-vtable-calls-v1.json`, SHA-256
`2450e40fb1aa99f64b094890e8a0bc5e27f233d169509687702cf6b7d1302391`.
