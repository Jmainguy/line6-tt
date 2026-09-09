# AHW1 state-only relocation installation

2026-08-31: USB commit and complete physical active readback passed.
**Normal reboot and relocated runtime acceptance remain pending.**

Artifact directory:
`evidence/derived/firmware/phase6/ahw1-state-relocation-20260831/`.
`tools/build_ahb_state_candidate.py` builds twice with only AHW1 enabled,
requires exact reproduction of the accepted original near payload, relinks
state only, checks undefined symbols, packages and checks both complete TMFs,
and preserves rollback. Both builds match byte-for-byte.

- MainCode: 222348 bytes, SHA256
  5cfecc7863f2c3924bde215fcc26241e7c39a3a99542593c2c2fe5ba3c4415ad.
- TMF SHA256:
  8b97945593dec9b24d8fe724ac8796f39e2613b6cc07f85eff88850beb770542.
- Near code: 2610 bytes; 690 bytes headroom, up from 140.
- State: 548 bytes at 200020a4..200022c8; three trailing padding bytes.
- First descriptor extent/hook unchanged, stale near bytes zeroed;
  protected secondary and subsequent archive records unchanged.

The saved artifact itself passed actual linked ARM bridge commands, modeled
SD failure/retry/reverse update, relocated AHW1 observations, acquired TT
bootloader validation/loading/handoff and first-task startup. This is in
addition to the previous deterministic build test, not an inference from an
unrelated passing artifact. Physical AHB SD behavior remains to be tested.
Documented bus reachability: PHASE6-AHB-SD-REACHABILITY.md. Ownership/bounds
and known-condition snapshots: PHASE6-AHB-EXPANSION-STATUS.md and
PHASE6-AHB-WORD-DIAGNOSTIC.md. Dormant/transient writer risk is not eliminated.

## Preflight and commit

USB 1/97; bridge idle/error0; both TT ALSA PCM substreams closed; health clean.
Fresh physical `preinstall-active.bin`: 222308 bytes, envelope SHA256
bf7f9c11334d6ccde351153160c92063a0e9b11f6a29d9742830fcde20bae8e4.
Independent inner/outer validation returned exactly the preserved
`rollback-image-00.bin`, SHA256
4dea73f72484daa60f866cb672e6bef61e2b104105b2f4106ea1f4145ee10abf.

Native release client staged `build1/image-00-decoded.bin` with that exact
active envelope hash and `--allow-recovery-state-change`. Stage reported:
222860 bytes, SHA256
dab772dcbc7aeb88c236efff1e938aec68aea9627e8f38d3d33089b8229351e8,
active_slot_changed=false. Commit with that exact staged hash returned
`commit=verified` and the identical physical active hash.

After commit: state3/error0, total222860, next_packet3483, CRCbfea9238.
Health CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0. No U6 flash erase/program,
tone/routing change, or software reset was performed. Existing running code
remains the old unrelocated AHW1 until normal reboot. Build manifest booleans
describe build-time state; this installation record supersedes its installed=false.

## Next live acceptance

One normal power cycle, no buttons or SD swap. Confirm new enumeration,
idle bridge and clean health. Acquire AHW1 and require state magic TTB3 at
its first word; compare the unallocated remainder against earlier snapshots.
Then perform a full read-only physical active backup; require the committed
envelope hash before considering any SD write from the relocated runtime.
The first SD operation after boot must be read-only. Check audio operation
and state stability under known conditions. Do not claim relocated rollback,
audio stability or Phase 6 completion from commit success alone.

## Live relocated acceptance, USB 1/98

The next check found new enumeration 1/98, idle/error0 and clean architectural
health. `postboot-ahb.bin` is 8028 bytes, SHA256
b538eee699bac5a8a845330b1848811bf43e1cbb4d8dc9486199991210d6264d.
Its first 548 bytes equal TTB3 plus 544 zeros exactly, followed by three zero
padding bytes. All 7477 bytes after that padding equal the pre-relocation
baseline; no change was observed there across this boot.

The first SD operation was a full read-only `postboot-active.bin` backup.
It returned 222860 bytes and exact committed envelope SHA dab772dc...9351e8.
Independent inner/outer validation returned the saved candidate byte-for-byte.
After SD read, AHB SHA256 is
9eb028ec828aff78f1c2b26ed7c4db126b8ee858e02dba59729169999a11f82a.
Changes are confined to the 512-byte sector buffer, offset36..548. Its used
prefix matches the last physical envelope sector; the 36-byte transaction
header and everything outside the state remain unchanged. This is actual
hardware read evidence using the relocated buffer, not merely a DMA model.

### Bounded USB duplex check

Ran ten-second 48-kHz stereo S32_LE playback from /dev/zero and capture into
/dev/null, starting 1.369 seconds apart. Both were RUNNING during acquisition:
playback PID1204006 hw_ptr131568/appl_ptr150000; capture PID1204078
hw_ptr65808/appl_ptr60000. Ring occupancy100/68, error fields zero. Both
processes exited0 without XRUN reports; both substreams were closed afterward.
No PCM samples were retained. During/post duplex AHB dumps both equal the
post-SD SHA above. Health remained CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0.
This is a short transport/stability check, not analog clean-path measurement
or long-duration/relocated-Bluetooth acceptance.

### Physical rollback and reinstall without reboot

Through the running relocated bridge, staged the exact saved unrelocated
rollback image with current active hash dab772dc...9351e8. Physical staged
verification returned222308 bytes/SHA bf7f9c11...bae8e4, active unchanged.
Commit verified physical active SHA bf7f9c11...bae8e4; health stayed clean.
Then staged the relocated candidate again with that rollback active hash.
Stage returned222860 bytes/SHA dab772dc...9351e8, active unchanged; commit
verified the exact physical active hash dab772dc...9351e8 again.

Final bridge state3/error0, total222860, packet3483, CRCbfea9238; health clean.
`post-rollback-restore-ahb.bin` SHA256
5461c97bd78f1348d807724e2631c38e3b630681b644c6e299adc8addce4eb1f.
All bytes beyond the 548-byte state equal the initial postboot dump, including
padding. The device continued running relocated code throughout; no reboot
was requested or performed for this test. This proves physical storage rollback
and reinstall through relocated state, not rollback boot or power-loss recovery.
RecoveryCode/U6 were not changed. Current running and stored candidate agree.

Data-only relocation now has normal boot, read/write, reverse-update and short
USB duplex evidence. The next work is expanded Phase 6 diagnostics; the full
Phase 6 hardware discovery gate remains incomplete. No additional reboot is
needed just to clear committed transaction state; BEGIN supports the next
transaction from this state.
