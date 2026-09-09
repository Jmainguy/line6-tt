# Property-write traffic accounting

Offline raw-instruction check for interpreting the DTX1 counter snapshot.
No stock helper was invoked and no custom DSP write was implemented.

`property-frame-call-instructions.txt` proves that 0x10082832 preserves
two caller fields in an eight-byte stack object, selects operation 5, and
passes the caller's payload pointer and byte length to 0x1008257a.
`property-frame-size-instructions.txt` resolves the next steps:

- 0x10082596 sets the header request identifier to 0xffffffff.
- 0x1008249a forms the operation/word-count word and sends an eight-byte
  proxy header via 0x10082488.
- It sends the eight-byte object/property fields next.
- 0x100825ac..b8 sends the caller's payload length, tail-calling the
  same stream writer.

Consequently a successfully enqueued operation-5 property write with a
four-byte scalar payload adds **20 bytes** to this ring's published count:
8 proxy + 8 object/property + 4 value. This is an inner-ring byte count,
not an outer SSP packet length. The outer transport framing is separate.
The request identifier here is the notification sentinel, not an allocated
pending-request ID; counter reclamation must not be described as a DSP
property acknowledgement.

This does not predict exactly 20 bytes per user gesture. The app can emit
many intermediate values, extra properties, reads or model loads; different
value types have different lengths. Two isolated four-byte writes would
account for 40 bytes, but observing 40 does not identify the property or
prove it changed. Failure after a partial enqueue further invalidates a
whole-message count interpretation. The source writer's blocking and
ownership hazards remain documented in `PHASE6-DSP-TRANSMIT-BOUND.md`.

The latest no-stimulus DTX1 baseline is all four counters 0x34e1c.
A user-controlled app parameter change and restoration was requested;
no confirmation or after-stimulus measurement exists in this document.
All raw evidence files named above are under `evidence/derived/firmware/phase6/`.

The offline proxy decoder now distinguishes scalar opcode-5 writes from
opcode-8 reads, preserving raw value bits without assuming float/int/bool
semantics. Four new tests and fourteen existing proxy tests pass, including
cross-rejection of reads/writes, exact lengths, notification identifier,
truncation and malformed word counts. This adds no sender or runtime write.

## User stimulus correction and observed traffic

The user has no phone app installed. Instead they pressed the front Tone
button and changed A to D. This supersedes the requested app parameter test;
record it as a preset-change stimulus, not an isolated scalar write.

At 22:37:03 UTC, five post-stimulus samples in
`dsp-tx-snapshot-v1/preset-a-to-d-observation-01.json` showed all four TX
counters at 427804, versus the preceding idle baseline 216604: an increase
of **211,200 bytes**. Both cursors were 284, matching modulo 512. The queue
was drained in every post-stimulus sample, and consecutive sample deltas
were zero. Processor health and idle/error-zero bridge status were unchanged.

This correlates a real user preset change with substantial outbound DSP
traffic. The magnitude is consistent with more than a lone scalar message,
but metadata does not expose message contents: do not claim an exact number
of property writes, specific model loading, or successful audio processing.
The interval may include other unobserved stock activity. No custom DSP
write was sent. The observation script's `controlled_stimulus=false` means
the script applied none; this section records the user's external action.

A subsequent local effect-shadow read returned FX1=0, FX2/3/4=1,
postcomp=1, Wah=0. No matching pre-stimulus shadow sample was taken here;
these values are local shadows, not DSP acknowledgement or bypass proof.
