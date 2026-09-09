# Custom USB editor protocol

## Transport

The candidate firmware redirects the normal-mode request-`0x68` stream's
stable updater thunk at `0x10017538` from Thumb target `0x14010ded` to the
adjacent editor handler at `0x140109dd`. USB remains vendor/device control
traffic with `wValue=wIndex=0`, OUT request type `0x40`, IN request type
`0xc0`, and at most 64 bytes per transfer. The separate RecoveryCode image is
unchanged, so Tone+Tap recovery retains the stock updater handler.

## Request and response envelopes

Requests are not length-prefixed:

```text
u32le command_id
u32le input_message_type = 1
byte[] command-specific body
```

Responses are length-prefixed:

```text
u32le output_message_type = 1
u32le body_length
byte[body_length] body
```

This asymmetry is proven independently by the Android
`ToneMatchEdit_Remote::DoCommandCommon` call sites and the firmware handler at
`0x140109dc`. Earlier project code incorrectly treated the second request word
as `body_length`; that implementation and its vectors have been replaced.

## Session handshake

Commands 7 through 13 require the firmware editor state flag set by command 4.
The official Android service hands the complete raw symbol table to
`ToneMatchEdit_Remote::Handshake`, which sends its standard CRC-32 as a single
little-endian word. For the pinned 16,199-byte TT table:

```text
symbol-table SHA-256 = 4383c924a7b43e4017585c525312b06d6315984122751632c63a6ce502d13fae
symbol-table CRC-32  = 0x47a1c673
command-4 request    = 04000000 01000000 73c6a147
successful body      = 00000000
```

The CLI automatically performs this handshake before every protected editor
operation. A mismatched table returns a nonzero signed result and never enables
parameter access.

## Implemented commands

| ID | Operation | Request body | Response body |
|---:|---|---|---|
| 1 | Version | empty | `version:u32` |
| 4 | Symbol-table handshake | `crc32:u32` | `result:i32` |
| 5 | Addressable slot count | empty | `count:u32` |
| 6 | Addressable slots | empty | `symbol_id[count]:u32[]` |
| 7 | Current model | `slot:u32` | `result:i32, model:u32` |
| 9 | Get parameter | `slot:u32, parameter:u32` | `result:i32, type:u32, value_bits:u32` |
| 10 | Set parameter | `slot:u32, parameter:u32, type:u32, value_bits:u32` | `result:i32` |

The set command is gated by `--confirm-write`. `editor-change-restore` first
reads the original typed value, writes and verifies the requested bits, then
restores and verifies the exact original type and bits. Before the first write,
it creates and synchronizes a CRC-checked `line6-tt-restore.bin` journal without
overwriting any existing journal. Restoration is attempted even when change
readback fails. The journal is removed only after exact restore readback;
following a crash, disconnect, or failed restore, run
`editor-restore-journal --confirm-write` to retry from that durable record.

## One-shot hardware acceptance sequence

No command in this section should run until an unmodified stock reflash has
completed and normal mode plus Tone+Tap recovery have both been re-entered.
After the audited editor TMF is installed, the bounded acceptance sequence is:

1. Read stock request-1 version and editor command-1 version.
2. Run `editor-snapshot`; it performs the symbol-table handshake, enumerates
   all addressable slots, and reads every slot's current model without writes.
3. Save the snapshot output as the pre-change tone-state record.
4. Select one reversible continuous parameter, record its typed value, and run
   `editor-change-restore` with a nearby in-range value.
5. Require changed-value readback and byte-exact restoration readback.
6. Power-cycle normally, repeat the read-only inventory, then confirm Tone+Tap
   recovery still answers UUE protocol query `01 04 04 04`.

Any failure stops the sequence. It does not justify trying alternate frames on
the same boot.
