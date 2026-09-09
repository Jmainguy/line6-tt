# Phase 7 Bluetooth transport checkpoint

Status: **SPP carrier, IAP lifecycle, outer robust transport, editor stream,
the first response-envelope word, and orderly teardown proven live. Full
GetVersion body acquisition remains the next live gate.**

## Live identity and carrier

The paired TT is `AMPLIFi_TT_c9` at `00:07:80:9E:84:C9`. A direct SDP query
returned a 101-byte Serial Port Profile record and unambiguously assigned UUID
`0x1101` to RFCOMM channel 1. The same device also advertises A2DP Audio Sink
and vendor UUID `00000000-deca-fade-deca-deafdecacaff`.

The Android application opens an *insecure* RFCOMM socket using the standard
SPP UUID. The native Linux probe now matches that with `BT_SECURITY_LOW`.
An HCI trace over an already active ACL link proves successful L2CAP PSM 3 and
RFCOMM setup: SABM/UA for the multiplexer and DLCI 2, modem-status exchange,
and RFCOMM credit traffic. Java forwards socket bytes unchanged between RFCOMM
and `libAmplifiRemoteNdk.so`; there is no Java-side packet transformation.

Repeated USB Bluetooth-adapter removal can change controller state and make a
new RFCOMM connect block while BlueZ rebuilds BR/EDR state. This is a host
carrier issue, not a TT protocol response. Probes therefore resolve the live
controller/device again and impose a process-level connection deadline. The
ordinary WirePlumber Bluetooth connection is restored after an isolated probe.

## Exact IAP lifecycle

Native disassembly proves the application sends these plaintext tokens on one
RFCOMM connection:

1. state 2: `IAP x OK` (8 bytes);
2. five 200-ms ticks later: `IAP x START` (11 bytes);
3. five more 200-ms ticks later: enable robust-channel writes.

Closing is layered. `L6BspMsgPort::close()` first calls
`MsgPort_Stream_Close`. In connected state 3, the stream enters state 11 and
the deferred sender emits a router type-1, header-only reliable-stream control
with flag `0x02`. Only after that inner close does the outer SPP close write
`IAP x STOP` (10 bytes), wait 250 ms, change channel mode, and call
`RobustSerialMsgChannel_Stop`. A bare STOP resets the TT's outer robust sender
to sequence zero, but is not proof that the editor service released its inner
stream. This distinction explains why earlier probes could receive outer ACKs
while a new editor SYN remained unanswered. The native `changeMode(1)` path
only calls a local router event stub and emits no additional wire token. The
earlier zero-length-preamble and hidden-router-token hypotheses are retired.

## Robust link codec and live behavior

`tools/amplifi_protocol.py` now has a streaming robust-link parser that handles
noise, fragmentation, an embedded `55 55`, declared length, header CRC, and
payload CRC. Native empty packets encode payload CRC as `0x0000`, rather than
CRC16(empty) `0xffff`; both encoder and parser implement that exception.

The recovered editor stream-open is source `0x0203`, destination `0x03ef`.
Instruction-level reconstruction at `0x100880..0x100984` proves that the first
reliable-stream packet is router type 2, not the type-1 form used by subsequent
stream traffic. It contains the channel maximum payload (`240 - 12 = 228`) in
the high half of a little-endian word before the eight-byte stream header:

Live recovery on 2026-09-01 proved that a fixed stale-stream close can restore
one fresh reverse SYN without a hardware reboot. That session then exposed a
second missing layer: the reverse type-2 SYN carries stream flag `0x01`, while
the TT subsequently emits repeated type-1 flag-`0x10` controls. Outer robust
ACKs do not complete this inner handshake. The probe now requires the reverse
SYN and emits a fixed stream ACK (`0x10`) before GetVersion; teardown emits
ACK|FIN (`0x12`) before outer STOP. This corrected flow is not yet validated
from a fresh TT editor state. Attempts to repair the already-stale later state
with one evidence-derived ACK|FIN were outer-acknowledged but did not release
the binding; no sequence scan was attempted. A normal restart remains the next
clean validation boundary, at a user-convenient time.

`0c 00 00 28 03 02 ef 03 00 00 e4 00 00 01 00 21 00 10 00 00`

The known GetVersion stream-data vector is:

`10 00 00 18 03 02 ef 03 00 02 00 04 00 10 00 00 01 00 00 00 01 00 00 00`

After clean STOP, the TT repeatedly emits valid empty robust packets at outer
sequence zero. It acknowledges the host stream-open at host sequence 1 by
reflecting that value in its outer acknowledgement field. This proves the IAP
and outer robust layers accept the host frame. The corrected probe withholds
GetVersion unless a correlated `0x03ef -> 0x0203` router response first arrives;
none arrived in the clean session, so editor/router-open success must not be
claimed. A second run corrected an independent native-timing error by allowing
the initial 200-ms timer tick plus both five-tick delays. It produced the same
outer acceptance and no router payload, ruling out early SYN transmission as
the remaining cause.

Earlier dirty-session captures did contain router stream-control replies,
including `08 00 00 18 ef 03 03 02 00 02 00 02 00 02 00 00`, plus flag-`0x10`
control traffic. A host empty sequence-zero synchronization frame was ignored
after STOP, whereas application frames at sequences 1 and 2 were acknowledged.
The remaining sequence/credit uncertainty has now been removed by a second
instruction-level audit of the exact x86 native library.  At outer-channel
start, transmit sequence, last accepted peer sequence and peer-acknowledged
transmit sequence are zero, while header byte 5 is initialized from the
eight-entry receive pool.  Data enqueue increments the local outer sequence;
ACK-only packets reuse it.  Header byte 3 is the local sender sequence, byte 4
is the last accepted peer sender sequence, and byte 5 advertises the current
free receive count.  The current probe implements those rules.

The inner reliable-stream state is equally exact.  `MsgPort_Stream_Connect`
starts the local stream sequence at 1 and queues type-2 SYN.  Its deferred send
increments the local sequence to 2.  A correlated reverse SYN stores the peer
sequence and moves the stream to connected state; the required type-1 ACK is
therefore local stream sequence 2 and advances it to 3.  The first GetVersion
data packet is sequence 3.  Orderly ACK|FIN then uses sequence 4 before outer
`IAP x STOP`.  These are the constants in `tools/probe_amplifi_rfcomm.py`; they
are not a sequence scan or inferred trial values.  The remaining gate is now
strictly live: obtain a connectable RFCOMM page, require a correlated reverse
SYN, then require the read-only GetVersion reply.

The probe resolves its JSON/binary evidence paths before opening RFCOMM and
refuses to replace either file. If RFCOMM connection fails, it closes the
socket and persists a JSON failure record explicitly stating that zero IAP,
framed, and total payload bytes were sent. This makes a carrier timeout an
auditable negative result rather than an unretained traceback. Three focused
safety tests plus the 18 established protocol tests pass.

## Evidence

- `evidence/acquisitions/phase7-20260901/spp-live-sdp.json`

## Current Linux host state

On 2026-09-08 BlueZ still retained the TT as paired, bonded and trusted, with
the standard SPP, A2DP sink and PnP UUIDs plus vendor UUID
`00000000-deca-fade-deca-deafdecacaff`. The unplugged/replugged host adapter was
soft-blocked; it was unblocked and powered successfully. A profile-specific SPP
connect then ended in a bounded page timeout because the TT was not accepting a
Bluetooth page. No editor bytes were sent. This preserves the next gate: after
the required TT reboot, make the TT connectable once and run the already
corrected SYN/inner-ACK/read-only-request flow rather than changing protocols.
A later direct RFCOMM attempt after the phone was disconnected again exhausted
the five-second connection deadline before `connect()` completed.  Therefore
neither IAP nor robust/router bytes were sent; disconnecting the phone alone
did not place this TT into a page-accepting window.

After a normal restart and one press of the TT Bluetooth button, the corrected
probe connected in 4.302 seconds. The TT emitted a correlated reverse type-2
SYN from `0x03ef` to `0x0203`, sequence 1, maximum packet 228 and window 512.
It accepted host stream ACK sequence 2 and GetVersion sequence 3, then returned
one data-bearing response fragment at peer stream sequence 6. The original
probe stopped after `01 00 00 00`. Firmware-handler disassembly subsequently
proved this is response type 1, the first word of an eight-byte `{type,
body_length}` envelope, not the four-byte version body. The probe sent no
property or tone write. Its ACK|FIN used host stream sequence 4; the peer's outer packets
acknowledged host sequence 4 before the probe sent `IAP x STOP` and closed.
BlueZ subsequently reported the TT disconnected, paired and trusted.

`tools/verify_amplifi_rfcomm_get_version.py` independently validates the
immutable capture as incomplete: only four of the required twelve response
bytes were retained. The former `bluetooth-readonly-v1-report.json` is therefore
invalidated and must not be used as version evidence. The corrected inventory
client collects and validates the complete envelope and declared body.
- `evidence/acquisitions/phase7-20260901/rfcomm-over-active-acl.btsnoop`
- `evidence/acquisitions/phase7-20260901/rfcomm-over-active-acl.txt`
- `evidence/acquisitions/phase7-20260901/bluetooth-editor-iap-handshake.json`
- `evidence/acquisitions/phase7-20260901/bluetooth-editor-iap-handshake-v2.json`
- `evidence/acquisitions/phase7-20260901/bluetooth-editor-get-version-complete.json`
- `evidence/acquisitions/phase7-20260901/bluetooth-editor-native-connect-v4.json`
- `evidence/acquisitions/phase7-20260901/bluetooth-editor-native-timing-v5.json`
- `evidence/derived/ghidra-ndk/android-channel-assembly.txt`
- `evidence/derived/ghidra-ndk/transport-assembly.txt`
- `evidence/derived/ghidra-ndk/transport-tasks-assembly.txt`
- `evidence/derived/ghidra-ndk/msgport-stream-engine.txt`
- `evidence/derived/ghidra-ndk/msg-port-stream-assembly.txt`
- recovered `libAmplifiRemoteNdk.so` under `tmp/amplifi-apk/lib/x86/`
- `evidence/acquisitions/phase10-20260908-bluetooth-readonly-v1.json`
  SHA-256 `7c93b50878463e60b5b8e755c042255a0b4bdb00d4514df48ce8250ef9e2f362`
- `evidence/acquisitions/phase10-20260908-bluetooth-readonly-v1.bin`
  SHA-256 `655cfce2d3bb0b9dd1cf66024e7c4b2b28c825dd9567bd3188ffc795c745dad4`
- `evidence/acquisitions/phase10-20260908-bluetooth-readonly-v1-report.json`
  SHA-256 `d1adf6b3fcffc9fead592bcf3e053c8e698493be573c5f1683ed3adb15fb420a`
  (invalidated by the response-envelope correction)
- `evidence/acquisitions/phase10-20260908-bluetooth-inventory-v1.json`
  SHA-256 `f2fb76feb53aa334422179109af09af9ead218edfce3136d1df9ba012524479f`
  (failed closed after exposing the fragmented envelope; no writes)

## Historical next gate

### 2026-09-08 correction and USB page bridge

The physical-button prerequisite is removed. Interface-agent v14 operation
`0x183` calls the exact stock button-state handler at Thumb `0x1008733d`; six
live invocations returned zero with no journal or persistent write, and the
first immediately admitted RFCOMM. Use
`line6-tt agent-interface-bluetooth-page --confirm-volatile-write` for future
page windows.

E235's claim that the first `01000000` was merely four bytes of a twelve-byte
response is superseded by E238 and E239. Correct cumulative receive credit
showed it as a complete stream message. Exact native assembly subsequently
proved that `MsgPort_Stream_SetAutoFlush` sets stream flag `0x08`; application
data with stock auto-flush is therefore `0x0c`. The one silent DATA|`0x08`
experiment in E238 was not sufficient to falsify that contract and its negative
interpretation is retired.

A bounded capture after USB virtual paging returned bare scalar `1`, two
type-1/length-4 firmware-2.61 envelopes, and command-5 body `100`. Exact
constructor disassembly then corrected the endpoint model: enum 2
`kEditorMode` is `0x0202 -> 0x03ed`, while enum 3 `kLibrarianMode` is
`0x0203 -> 0x03ef`. The `100` result therefore proves the librarian path rather
than a shared endpoint.

On the corrected editor route, command 1 returns firmware 2.61, command 4
rejects the packaged 16,199-byte table CRC with result `-7`, and command 5
returns 16 addressable slots. Stock fallback command 2 reports the device's
actual table size as 23,493 bytes. Command 3 starts correctly but currently
stops after the robust outer transport's four-packet burst; bounded trials
retained 512 or 848 bytes and always completed FIN/STOP with no mutation. The
remaining ambiguity is outer ACK completion/packet release, not service
ownership, CRC construction, carrier access, or a physical control.

The offline-gated `tools/probe_amplifi_rfcomm_inventory.py` now performs one
connection containing version, exact symbol-table size/download, pinned CRC
handshake, addressable-slot enumeration and current-model reads. The 16,199-
byte table exceeds the 4,096-byte stream window, so the client replenishes the
inner window after each unique data fragment while separately acknowledging
outer packets. Every response must contain a complete eight-byte type/length
envelope plus its exactly declared body. It accepts only commands 1--7 and 9 with exact body sizes;
model-load command 8 and setter command 10 fail before socket transmission.
Outputs are create-new JSON plus the downloaded table, whose exact expected
SHA-256 is `4383c924...fae`. A connected failure also produces a create-new
partial transcript, and successful completion now requires the peer to
acknowledge the final outer FIN sequence. Sixteen directly focused probe and
verifier tests pass.

That gate is now superseded by the completed result below.

## Completed transport and typed-read result

Exact robust-channel reconstruction established that outer wire byte 5 is a
cumulative released-packet counter initialized to the eight-packet receive
pool. Renewing it once per accepted contiguous packet removed the four-packet
stall. TT firmware 2.61's command-3 implementation nevertheless blocks after
23,320 bytes because its 23,501-byte response exceeds the service's stream
buffer by 181 bytes. The client therefore uses the exact 23,493-byte table
extracted from this device's SHA-pinned image 5, after independently requiring
live command-2 size equality and command-4 CRC acceptance.

`phase10-20260908-bluetooth-inventory-v30.json` then completed firmware,
table, slot and current-model inventory. A following static audit of stock
`libAmplifiRemoteNdk.so` conversion routines at `0x000dc3d0` and `0x000dc4c5`
proved wire tag 2 is integer/symbol, tag 3 is Boolean and tag 4 is IEEE-754
float. `phase10-20260908-bluetooth-inventory-v33.json` used that ABI to read all
25 known `GuitarProc` routing properties with command 9. Its SHA-256 is
`1d77a852c43e3ad6f1665b28e7e03d88faec542e136e7a50ef08512000aabdf5`.
Every raw tag/value word is retained, all values match the expected semantic
classes, FIN/STOP completed, and no mutating command was sent.

That command-10 gate also passed. A stock Bluetooth pulse moved `FX3Mix` from
float bits zero to `0x3df5c28f` (12%), verified it, and restored exact zero
under a fsynced CRC-protected journal. More importantly, Linux USB
`agent-interface-set-tone fx3-mix 12` was independently observed by the stock
Bluetooth getter as the same `0x3df5c28f`; after USB restore, Bluetooth observed
exact zero again. The USB agent finished at epoch 40 with result/error zero and
all journals clear. The two oracle captures hash to `066f8b9e...ad6b8` and
`c24e3127...cd11`.

Bluetooth transport and the top-level cross-transport gate are complete. The
remaining product work is to expand the already-proven Linux USB surface beyond
its 23 top-level GuitarFlow controls to model-specific parameter editing and the
complete preset-bank workflows, keeping typed allowlists and first-original
rollback rather than exposing arbitrary raw writes.
