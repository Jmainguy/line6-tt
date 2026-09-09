# Root output/mute property dispatch — 2026-08-31

This verifies stock wrapper execution over a previously captured service
table, not a live DSP transaction or authorization to send writes.

`tests/test_root_property_dispatch.py` runs the pinned stock lookup at
`0x10087914`, write wrapper `0x10087f48`, and read wrapper `0x10087fc0`.
The original loader elements are loaded at runtime addresses. The historical
equal before/after service table and SWV1 snapshot provide descriptor data;
the latter is pinned to SHA-256
`7f8fb2d30f7204c2da64d159de40ced38284506629a30add801fa8877c3cf40c`.
Lock/unlock and the final proxy read/write calls are modeled leaves.

| Root property | Catalog key | Forwarded wire ID | Read tag |
| --- | --- | --- | --- |
| GuitInputGain | 0x25d | 1 | 3 |
| MainOutL | 0x399 | 2 | 1 |
| GuitEnable | 0x25f | 3 | 2 |
| Master | 0x260 | 4 | 3 |
| MainOutR | 0x39a | 5 | 1 |
| Ampout | 0x39b | 6 | 1 |
| Headphone | 0x261 | 7 | 1 |
| GuitOutputGain | 0x262 | 8 | 3 |

Unlike the front-end setter, these lower-level wrappers forward the named
outputs and mute property. Both pass the captured LPC Root object pointer
`0x10004368`, NOT its DSP peer-handle word, to their next layer. The next
layers are `0x100830d4` for writes and `0x10083158` for reads. The actual
descriptor search translates the catalog key to wire ID; no guessed mapping
or stubbed lookup is used. An absent key returns -21 without a proxy call.
Success and negative proxy results are preserved, with matching lock/unlock
calls and restored stack in every tested case.

## Important read/write contracts

- The write wrapper forwards the supplied typed-value pointer unchanged; it
  does not validate the value's tag against the descriptor here. Tests use
  poison value bytes and verify they reach the modeled next layer unchanged.
  This does not prove the downstream proxy or DSP accepts those bytes.
- The read wrapper sets only the first tag byte BEFORE invoking the proxy.
  If the modeled proxy fails without writing a value, the tag changes but
  the old scalar payload remains. Padding is untouched. A correct tag is
  therefore not evidence of a successful/fresh read.
- The stock lookup trusts its service index and descriptor count. Tests use
  fixed service 0 and captured validated metadata; no general host-address
  or arbitrary-service policy follows from this result.

36 dispatch cases pass: eight mapped keys and one absent key, read/write,
and success/failure. Combined with the Master setter/table tests, 74 pass:

```sh
/home/jmainguy/.cache/line6-tt-re-env/bin/python -m pytest -q -p no:cacheprovider tests/test_root_property_dispatch.py tests/test_master_setter_execution.py tests/test_master_level_table.py
```

Next required work remains the bounded asynchronous proxy-read completion
path: verified binding lifetime, request/reply correlation, and explicit
failure without accepting a stale scalar. This wrapper evidence is not a
reason to call the blocking getter from the USB control callback. Physical
connector behavior, applied values, rollback and all later phase gates remain
unproven. No live requests, recording, resets or firmware writes occurred.
