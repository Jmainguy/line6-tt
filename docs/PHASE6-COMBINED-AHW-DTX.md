# Combined RAM and DSP transmit diagnostics

2026-08-31, offline candidate only. No device traffic or installation in this
step. Current installed image remains the live-accepted AHW1 state relocation.

The new explicit `TT_DSP_TX_EXPERIMENT=1` preserves fixed DTX1 command29 even
when AHW1 command2c is selected. Default builds remain unchanged; baseline
builders/tests explicitly clear the override to avoid inherited flags.
The existing DTX1 body is unchanged: exact setup002969c0, phase1,
wIndex0, wLength36; response DTX1 plus32 byte reads at10003fcc..10003fec.
No DSP request, FIFO access, pointer traversal, metadata write or arbitrary
address is introduced. Static field semantics remain documented in
PHASE6-DSP-TRANSMIT-BOUND.md and tools/decode_dsp_tx_ring.py.

Real ARM boundary tests check all32 reads, response/stack guards and no reads
on wrong length/index/direction/phase. AHW1's existing boundary suite runs
with the override both off and on. Together with the DSP metadata decoder:
**33 tests passed in1.98s**. An initial test collection import-path error was
fixed before this passing run; it was not a firmware failure.

`tools/build_ahb_state_candidate.py --with-dsp-tx` first reproduces the pinned
accepted baseline before rebuilding the selected variant. Two independent
relinks, decoded images and full archives match. Durable artifact root:
`evidence/derived/firmware/phase6/ahw1-dtx1-state-20260831/`.

- MainCode222348 bytes, SHA256
  94a69154721b0c1ade9c3a466ccbf515239ec114e9dd720552f12f111a821942.
- TMF SHA256
  1b0b1dcbb0684fd6d0adb41735a3e4d86dd85bedfa40470930af53eea22ad7b1.
- Near code2666 bytes, remaining634 bytes; state remains548 bytes at200020a4.
- Relative to the running relocated image, all2030 changed bytes are within
  the existing near-code extent or primary CRC field. Every descriptor,
  relocated state byte, other element and secondary byte remains exact.

The saved candidate passed the real ARM bridge command harness, including
DTX1/AHW1 responses in initial/error/postcommit/postrollback states, full
modeled SD stage/verify/commit, injected failure/retry, and reverse update to
the exact currently running relocation. It also passed acquired TT loader,
handoff, startup and first-task execution. DTX1 snapshots leave metadata,
the entire AHB bank and modeled SD operations unchanged. Synthetic metadata
in this execution test is not a live DSP observation.

`current-runtime-rollback.bin` is the exact running relocated image SHA
5cfecc7863f2c3924bde215fcc26241e7c39a3a99542593c2c2fe5ba3c4415ad.
The builder's differently named `rollback-image-00.bin` is its original
unrelocated baseline, not the most recent runtime; do not confuse the two.

No installation yet. Existing Rust DTX1 decoding already checks exact magic
and length. Known-state combined live observation remains required. This
restores concurrent visibility for DSP transport discovery, not permission
to submit property reads or proof of exclusive producer ownership. Additional
Phase6 decoders and the bounded asynchronous DSP read integration remain open.

## Installed over USB; restart pending

Subsequent preflight found USB1/98, health CPUID412fc231 AIRCRfa050000
SHCSR/IPSR0, both ALSA substreams closed, and prior completed transaction
state3/error0. Fresh `preinstall-active.bin` returned222860 bytes/SHA256
dab772dcbc7aeb88c236efff1e938aec68aea9627e8f38d3d33089b8229351e8.
Independent envelope validation equals `current-runtime-rollback.bin` exactly.

Staged `build1/image-00-decoded.bin` using that exact active confirmation and
the explicit state-change flag. Stage returned222860 bytes/SHA256
dc296b65ee0fb1ed833e87f52e1b61ca322f672d93222bdbae25bc931cef388b,
active_slot_changed=false. Commit using that staged hash verified the exact
physical active readback. Final state3/error0, total222860, packet3483,
CRCfc681ef0; health unchanged/clean. No U6 write, tone change or reset.

The stored candidate now contains combined DTX1/AHW1, but running code remains
AHW1-only until restart. Do not send command29 yet. After a normal reboot,
confirm changed enumeration, idle state, health and exact physical active
hash. Then collect the fixed DSP transmit snapshot and AHW1, decoding the
former as a non-atomic observation, never as producer-reservation authority.
No live combined decoder or Phase6 completion is claimed by this commit.

The next transport investigation remains whole-frame producer exclusion.
Existing owner/caller evidence shows model selection reaches10082bd4 from
10083058 and100830a0;10083a8c can invoke10083058 through parsed model records.
That call graph alone does not prove a single owning task, so neither these
entry points nor an empty DTX1 snapshot authorize injecting a new producer.

## Pinned postboot validator prepared

`tools/validate_combined_diagnostic_boot.py` checks the exact current release
client hash, rejects pre-restart USB1/98, requires idle bridge and expected
health, then acquires/validates the complete physical envelope and decoded
MainCode hashes before permitting DTX1. It checks USB epoch consistency
between acquisitions, collects AHW1 with exact initialized transaction header
and padding checks, and repeats health/idle checks. Reports preserve command
outputs even on failure. No reset, flash, PCM or DSP transmission is performed.
The old DSP validation tools retain their historical client/image/epoch pins;
they are not silently repurposed for this candidate.

Six tests pass in the focused suite, including rejection before storage/DTX
for the old epoch and rejection before DTX for a wrong physical image.
An actual invocation at `boot-check-01/report.json` rejected USB1/98 after
only bridge-status. The prior explicit health read was clean and the bridge
still reported committed state3/error0 CRCfc681ef0. Therefore combined runtime
acceptance still awaits the normal restart; no DTX request was sent.

## Restart checkpoint

Repeated checks across subsequent goal turns still find USB1/98, committed
state3/error0, CRCfc681ef0 and clean health. The intervening offline work
completed composed execution of all three sender wrappers and the direct
entry-reference inventory; see PHASE6-DSP-TRANSMIT-BOUND.md. These results
do not replace the pending combined-build hardware observation.

The next live gate is blocked on one normal physical power cycle. Do not
reflash the same candidate or use the live-disproven software reset. After
the user restarts, run the pinned validator into a new exclusive directory
such as `ahw1-dtx1-state-20260831/boot-check-02`, review its exact evidence,
then continue DSP ownership/integration and remaining Phase6 decoders.
The full phases3–10 objective remains unfinished and unchanged.

## Normal boot and combined live acceptance, USB1/99

After the user reported restarting, enumeration changed to1/99. The pinned
validator completed successfully; complete command transcripts, host state,
physical envelope and AHB dump are in `boot-check-02/` under this candidate's
artifact directory. Bridge returned idle/error0, health matched expected
CPUID412fc231 AIRCRfa050000 SHCSR/IPSR0 before/after. Full physical backup
was222860 bytes, exact SHA dc296b65...cef388b; independently decoded image
matched94a69154...821942. No firmware was written during this acceptance.

DTX1 returned words10008a0c,200,1c,1c,34e1c,34e1c,34e1c,34e1c (hex).
The fixed ring decoder classifies this non-atomic sample as structurally
plausible:512-byte capacity, zero queued/in-flight/unpublished/occupied bytes.
This is an idle observation, not exclusive-producer ownership or submission
authorization. Its32-byte metadata SHA256 is
936368f26188af2536846ecbc476fb8042024e876208ba965144f77228dea754.
AHW1 dump8028 bytes SHA256
9eb028ec828aff78f1c2b26ed7c4db126b8ee858e02dba59729169999a11f82a;
initialized transaction header and padding passed. Both audio rings initially
reported zero counters/occupancy/errors.

### Short combined-diagnostic USB audio check

Ran ten-second stereo48-kHz S32_LE silent playback from /dev/zero and capture
to /dev/null, starting1.375 seconds apart. No PCM samples were retained.
Both streams were RUNNING during sampling: playback PID1212275
hw_ptr132335/appl_ptr156047; capture PID1212347 hw_ptr66336/appl_ptr66000.
Playback/capture ring occupancy110/72 with error fields zero. DTX1 remained
byte-identical to the idle sample; during-duplex AHW1 (`duplex-ahb.bin`)
matched the hash above. Both audio processes exited0 with no reported XRUNs;
both substreams subsequently closed. Final health was clean, bridge idle,
and DTX1 still matched. These are bounded USB transport observations, not
analog output, DSP bypass, Bluetooth-load or long-duration acceptance.

The combined diagnostic now has known-state hardware observations; the restart
blocker is resolved. No further restart is required for these reads. Continue
whole-frame ownership/integration and the other Phase6 decoder gaps; Phase6
and the overall objective remain incomplete.
