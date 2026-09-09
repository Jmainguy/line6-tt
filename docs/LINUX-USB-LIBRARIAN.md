# Linux USB librarian

`packaging/line6-tt-librarian.sh` is the supported high-level workflow for the
AMPLIFi TT's 100-slot tone bank. It uses the exact hash-pinned v18 RAM agent,
loads it only from a fully idle loader state, and keeps it resident across
operations. No Windows, Wine, phone, Bluetooth editor, or SD-card removal is
required.

From the repository root:

```sh
packaging/line6-tt-librarian.sh status
packaging/line6-tt-librarian.sh list
packaging/line6-tt-librarian.sh select 99
packaging/line6-tt-librarian.sh export 99 ./slot-99-export
```

`list` reads all 100 device names in one USB session. `select` accepts every
slot from 0 through 99 and verifies the device's selected-index readback.
`export` creates both the exact native object and stable named editor JSON.

To import an official AMPLIFi-family `.l6p` file:

```sh
packaging/line6-tt-librarian.sh import-l6p 99 ./my-tone.l6p \
  ./import-operation --confirm-persistent-write
```

The operation directory must not exist. The wrapper acquires and verifies a
fresh complete 100-slot backup, uses the target slot as the native template,
imports the official tone plus every TT-native metadata field, validates the
result, creates a durable recovery journal, commits and activates it, downloads
it again, and requires byte-for-byte equality. It refuses an existing output
directory so evidence is never silently overwritten.

Named edits use schema `line6-tt-tone-patch-v1`:

```json
{
  "schema": "line6-tt-tone-patch-v1",
  "edits": [
    {
      "object": "GuitarProc",
      "model": "ToneMatchGuitarFlow",
      "property": "ChannelVolumeState",
      "boolean": null,
      "scalar": 0.5,
      "integer": null
    }
  ]
}
```

Apply and retain it with the same complete backup/journal/readback gate:

```sh
packaging/line6-tt-librarian.sh apply-patch 99 ./patch.json \
  ./patch-operation --confirm-persistent-write
```

The editor accepts only catalog-bounded, executable-proven property types,
all three labeled MixType enums (`WetDry`, `ModWetDry`, `Wet`), and the forty
app-visible synchronized-note selectors from `Off`/whole through 32nd. Two
rotary fields explicitly marked `Hide` by Line 6 remain hidden and read-only.
It does not expose unresolved raw values.
The original complete bank in each operation directory is the authoritative
manual rollback source; terminal committed journals are deliberately not
treated as accidental-crash recovery requests.
