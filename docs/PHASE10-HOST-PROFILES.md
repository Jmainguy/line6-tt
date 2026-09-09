# Phase 10 host-side persistent profiles

The Linux client now has a CRC-protected, versioned profile format for the
controls implemented by the volatile v13 agent. This provides durable desired
configuration without writing the TT's SD card or internal flash.

New profiles use schema `line6-tt-interface-profile-v2`; existing sealed v1
profiles retain byte-for-byte CRC compatibility. Both schemas retain four
nullable output-property fields for wire compatibility, but validation requires
them to remain null: live correlation disproved the presumed physical
mute/enable semantics. V2 adds `guitar_route` with only `main` and `amp`, the
live-proven stock Amp/Main guitar split; v1 rejects that field semantically.
Other supported optional fields cover guitar enable, Master index 0..24, preset A..D, clean
mode, and a map containing only the 23 compiled tone names. Continuous tone
values are integer percentages 0..100; boolean and mix-type values must be 0
or 100. Unknown JSON fields, unknown control names, noncanonical values,
incorrect schema and CRC mismatch all fail before USB is opened. Clean mode
and tone edits cannot coexist in one profile.

The CRC is calculated over a deterministic canonical payload whose tone map is
ordered. `interface-profile-seal` writes a new file with `create_new` and will
not overwrite an existing profile. `interface-profile-validate` performs no
USB access. `interface-profile-apply` requires `--confirm-volatile-write`,
revalidates the CRC, derives the complete bounded command plan before the first
mutation, and uses v13's acknowledged first-original journals. On any command
failure it attempts clean restoration and restore-all before returning the
original error plus rollback status.

This is host persistence, not onboard persistence: a TT reboot returns to the
stock saved state. Automatic login/boot application can be layered on this
format later, but should not be confused with changing device flash. Onboard
persistence remains prohibited until a recoverable storage transaction and
power-loss behavior are separately proven.

Five profile unit tests cover canonical round-trip, legacy-v1 CRC compatibility,
bounded v2 guitar routing, continued rejection of raw output mirrors, CRC corruption, unknown
names, value domains, clean/tone exclusion, and deterministic command order.
The complete Rust suite has 82 passing tests and strict Clippy passes. Profile
application was then exercised live with a one-control profile containing the
already-proven `FX1Mix=37%` operation. Seal produced CRC32 `0xaed09437`, offline
validation passed, application produced journal/changed mask `0x4`, and
restore-all cleared both masks. V11 finished generation 15 at epoch 8/8 with
zero result/first-error and no live journal. The profile did not touch TT
storage.

## Optional reboot session

`packaging/line6-tt-profile-session.sh` first validates the profile without USB,
then loads the pinned v13 image with its full SHA-256 confirmation, verifies the
ABI, prepares its idle worker, and applies the profile. It refuses an unknown
resident agent rather than risking the live-disproven v11/v12 stack. The matching user service is packaged but is not
installed or enabled automatically. Its default paths are documented directly
in the wrapper and can be overridden with `LINE6_TT_BIN`, `LINE6_TT_AGENT`, and
`LINE6_TT_PROFILE`.

This makes post-reboot restoration reproducible while retaining the intended
boundary: the permanent device image is only the small loader, v13 remains a
replaceable RAM module, and desired configuration persists on the Linux host.
Process-level tests prove validation occurs first and that only exact-hash v13
is loaded and prepared before apply.

The packaged path was subsequently exercised after an explicitly reported
fresh TT restart. The initial tone-status request failed because no volatile
agent remained; the wrapper validated CRC `0xaed09437`, loaded the pinned v11
hash, verified `P10E`, and applied `FX1Mix=37%`. The live journal/change masks
became `0x4`; explicit restore completed at epoch 2/2 with zero errors and
cleared every journal. Firmware remained 2.61 and 48-kHz stereo-duplex USB
audio remained healthy. The service remains deliberately uninstalled and
disabled; enabling automatic login application is a user policy choice.

## Schema-v2 route checkpoint

The live-proven Amp/Main guitar split is now represented by
`guitar_route: "main"|"amp"` in schema v2. It maps only to acknowledged v13
requests `0x194/0x195`; it does not re-enable the rejected raw output fields.
The historical sealed v1 fixture still validates at its original CRC32
`0xaed09437`, while the route-main v2 fixture seals at `0xa57be42e`. The full
suite now has 109 Rust unit tests and 18 wire tests, with strict Clippy clean.

The first live v2 attempt reached no mutation: all three stock worker slots had
already been consumed during the current normal boot, so preparation failed at
phase 1/task 0/epoch 0 with no journal. The inactive agent then stopped cleanly
and USB audio remained enumerated. One normal reboot is required for the
successful v13 profile-apply/restore acceptance; no cable change is needed.

That fresh-boot acceptance subsequently passed on USB `001:034`. The packaged
path validated CRC before USB, loaded exact v13, checked its tone ABI, prepared
task 13, and applied route-main at epoch 1 with journal mask `0x4`. Exact
restore at epoch 2 cleared the journal; retirement and guarded STOP left the
loader idle/error-free and 48-kHz stereo-duplex audio present. Schema-v2 host
persistence is therefore live-proven. Automatic service enablement remains a
user policy choice rather than an acceptance requirement.
