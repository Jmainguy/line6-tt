# Read-policy binding provenance

## Revocation primitive now blocks stale prepared requests offline

`firmware/tt-read-policy-lifetime.h` implements bounded revocation over the
custom policy only. It publishes count zero, terminally disconnects the local
reader while preserving request/high-water IDs and SEND_FAILED, then clears
up to 16 previously published binding records. Counts exceeding 16 are never
followed. All operations require the same external serialization as encoding,
submission, reply handling and model-lifetime hooks.

After revocation, both new encoding (zero policy count) and a previously
encoded/prepared request (terminal lifecycle) are rejected. A late matching
reply cannot restore an old result. Stock objects, pool state, frame-owner
counts and physical transport are untouched; revocation is not peer request
cancellation. It is idempotent and does not automatically re-enable on a
successful stock send or model-change return.

The actual-C test covers all seven lifecycle phases and policy counts 0..16,
checks a sentinel immediately after the published records, preserves burned
IDs, rejects late replies/new prepares/stale submission, and checks repeated
revocation and corrupt-count/null-storage handling. Five targeted policy,
submit, encoder, lifecycle and reply tests pass under the host test setup.

This is an unlinked primitive, NOT a hook installed at `10082bd4`. Startup
activation, all relevant teardown/rebind entry hooks, privilege/serialization,
ARM cost and successful reconstruction of verified bindings remain necessary.
Later-phase preset operation must rebuild policies through a proven generation
mechanism; permanent disabling is only the initial reader's fail-closed state,
not fulfillment of the full preset-control goal. No device state changed.

## Model-replacement boundary precedes frame ownership

`10082bd4` resolves the source, allocates/registers the model-change request,
then calls `10082020`. That sender destroys existing children through
`10081eec` and removes listeners through `10081e84` **before** invoking the
outbound model proxy method. Therefore the three frame-builder admission
hooks cannot also serve as binding-lifetime hooks: by their entry, local
objects may already have been destroyed. Frame serialization and binding
validity are distinct requirements.

After the send returns nonnegative, `10082bd4` calls the blocking collector
`100823cc`. Only a nonnegative collector result leads to storing the new
model identity at object+0x10 and calling `10082b38`. A completed frame or
successful send return cannot be used as the binding re-enable point. The
later local reconstruction and service descriptor refresh must also succeed.
Failure branches clean up pending state or return without reconstructing;
an invalidated custom policy must remain invalid on these paths.

An entry hook on `10082bd4` is an early conservative invalidation candidate
for model replacement (including attempts that subsequently fail validation).
It does not cover every destructor/rebind path by itself; the separately
identified `10081f1a`, recursive destruction, connection teardown and startup
must remain in the lifecycle coverage audit. No hook is installed here and
no automatic successful-return re-enable policy is approved.

Raw evidence pins the `10082020` send call, collector call, negative-result
branch, model identity store and reconstruction call. Decompilation in
`read-policy-model-replacement.txt` connects the sender to child/listener
teardown; `read-policy-model-replacement-raw.txt` preserves the outer ordering.
The next implementation must keep the binding-invalid state across both
transport waiting and local reconstruction, independently of frame-owner
count and independently of whether the physical USB connection remains up.

## Object lookup and reuse invalidate pointer-only checks

`10082cc4(parent, symbol, out)` does not allocate a fresh peer handle. It
walks existing children, reads a catalog descriptor through child+0xc and
`100819b0`, compares returned descriptor word +8 with the requested symbol,
and returns the **LPC child pointer**. The subsequent property read obtains
the peer handle from child+4. Runtime object creation remains a separate
path; this lookup cannot establish fresh identity merely by succeeding.

Object destructor `10081ec4` removes listeners and returns the object to
the pool at context+0x660 under the context mutex. The pointer is therefore
reusable storage, not a generation identifier. Defined direct callers are
recursive child teardown `10081eec` and object unlink path `10081f1a`.

Crucially, `10081eec` saves a child's sibling pointer, recursively destroys
its children, frees the child, and only after the whole traversal clears
the parent's child head under the context lock. An interrupt-disabled
snapshot can consequently catch a reachable-looking pointer whose object
has already been freed. IRQ masking creates a coherent instant, not proof
that the tree is between lifecycle operations. Checking slot alignment and
tree reachability alone cannot authorize a property read.

The future binding policy needs lifecycle participation: invalidate affected
entries before model/child teardown begins, and publish bindings only after
successful reconstruction. A blanket immutable SRAM address check or a
single snapshot of the service table does not close that requirement. The
first narrow reader may invalidate permanently on a relevant replacement,
but later-phase preset support must rebuild bindings with proven identity.
No invalidation hooks or approved live bindings are implemented by this trace.

Evidence: `read-policy-object-lifetime.txt`, `read-policy-object-lookup-raw.txt`,
`read-policy-object-free.txt`, `read-policy-object-free-raw.txt`, and
`read-policy-object-free-callers.txt`. Instruction regression pins catalog
lookup, pool return, recursive free ordering and late child-head clearing.
No object destruction, preset change or device operation was requested.

## Descriptor initializer projection resolved

`10087984` obtains the property's catalog count through `10082d1a`, refuses
counts exceeding the supplied destination capacity, and calls `10082d30`
for each 32-byte property record. It copies source +8 to runtime descriptor
+0 (key), source byte +12 to runtime +4 (tag), source +16 to runtime +8
(wire property ID), then source +20/+24 to runtime +12/+16. Runtime stride
is 20 bytes. Only the tag byte is written at runtime +4; adjacent padding
must not be assigned semantics. The successful loop publishes its count
after all records; error may leave a partially initialized destination.

The catalog reader `10081a6c` uses the model's +0x2c property-table offset,
+0x1c count, and 32-byte record stride through `10081842`. This is catalog
enumeration, not a DSP round trip allocating new property IDs.

Applying that projection to pinned image 5 yields:

| Model / property | Catalog key | Tag | Wire ID |
| --- | --- | --- | --- |
| Main / GuitEnable | 0x25f | 2 | 3 |
| GuitarFlow / FX1Enable | 0x240 | 1 | 15 |
| GuitarFlow / GateEnable | 0x245 | 1 | 20 |
| GuitarFlow / CabEnable | 0x246 | 1 | 21 |
| Tuner / Enable | 0x251 | 2 | 3 |

Duplicate wire ID 3 in different models is expected to require the correct
peer object handle; it is not a globally unique property identity. No clean
signal, routing effect or live object validity follows from these names.

`catalog_audio_properties.scalar_read_candidates()` now projects scalar
records but leaves every object handle null and every live-binding/submission
flag false. It cannot populate a live policy on its own. Tests verify the
five mappings and rejection of unknown catalog data; instruction tests pin
the count bound and key/tag/ID stores against image 0. Next required evidence
is bounded access to the corresponding initialized service/object records
and invalidation on replacement, not another guessed property number.

New evidence: `read-policy-descriptor-init.txt` and
`read-policy-descriptor-init-raw.txt`. No device access or firmware change.

Offline pinned image-0 investigation; no live policy entry approved.

The stock property getter `10087fc0` holds service mutex `10008e68`, calls
descriptor lookup `10087914(service_index, catalog_key)`, then obtains the
value tag from descriptor byte +4. It passes descriptor **word +8** to
`10083158`, together with the LPC object pointer from service-table record
+4. The service table is `100162c4`, record stride 20 bytes.

Lookup itself compares the requested key against descriptor **word +0**,
walking 20-byte descriptors from service-record +8, using record +16 as
count. Thus a named catalog key and the wire property ID are distinct fields.
The getter does not simply place its incoming catalog key on the wire.
Do not populate an allowlist with e.g. FX1Enable's symbol 0x240 unless the
matching initialized descriptor's +8 value independently agrees.

The downstream `10083158` uses LPC object word +4 as the peer object handle.
These are three distinct identities: service-table object pointer, peer
object handle, and descriptor wire-property ID. Fixed SRAM pointers or
catalog model numbers cannot substitute for the latter two.

`tt_scalar_read_binding` now names its encoded field `wire_property_id`.
Its synthetic test values are not approved live bindings. Scalar approval
also needs a checked descriptor tag (the previously traced scalar set is
1/2/3/5/7), allocation/lifetime validation and the remote read's semantics.
A boolean enabled flag cannot replace that evidence.

The getter's mutex cannot be acquired through the blocking stock API inside
the proposed USB critical section. Future policy binding should be copied
through a proven bounded consistency mechanism or captured at a verified
initialization boundary, then invalidated on object/model replacement.
The stock lookup has no explicit service-index bound or independent maximum
descriptor count; do not expose its raw arguments directly to the host.

Next: trace descriptor initialization to determine how catalog keys acquire
wire IDs/tags, and identify the exact bounded descriptor/object records for
one useful scalar. Existing shadow bytes are not remote readback proof.

Evidence: `read-policy-service-resolution.txt`,
`read-policy-service-resolution-raw.txt`, `read-policy-descriptor-lookup.txt`,
`read-policy-descriptor-lookup-raw.txt`, and prior `property-read-lifecycle.txt`
under the Phase 6 evidence directory. Raw lookup/tag/ID-forwarding sequences
are now pinned in `test_tx_producer_exclusion.py`. No device access occurred.

## Live fixed service table, USB1/99

After combined AHW1/DTX1 boot acceptance, the existing monitor successfully
read exactly320 bytes at100162c4, inside its already-authorized primary
range. No pointer was followed, DSP message sent or firmware changed.
Seven CRC-protected48-byte monitor responses cover this unaligned slice.
Raw protocol transcript and decoded JSON are preserved under
`evidence/derived/firmware/phase6/ahw1-dtx1-state-20260831/boot-check-02/`
as `service-table-transcript.json` (plain text despite suffix) and
`service-table-decoded.json`.

All16 table object fields are nonzero, sequential LPC pointers10004368 through
10004548 at32-byte spacing. Names from the pinned firmware image5 catalog
identify GuitarProc, Tuner, Gate, VolumePedal, Wah, FX1–4, Amp, Air, LiveCab,
StudioCab, PostComp and PostEQ; root keyffffffff is left unnamed. Keys,
descriptor backing pointers and capacities match the stock table exactly.
Descriptor counts are8,25,3,2,3,1,4,3,5,3,5,1,0,0,2,8 respectively; all
are within their static capacities. Zero descriptor counts for LiveCab and
StudioCab do not prove absent hardware, disabled cabinets or lack of models.

`tools/decode_live_service_table.py` validates exact response sequence1130..1136,
command/status/flags/body lengths and CRCs before extracting the320-byte
table. It validates fixed metadata against pinned image0 and labels names
only from pinned image5. Three tests pass in0.08s, covering the captured
table, partial/reordered/corrupt responses, metadata changes and count overflow.
The decoder leaves peer_handle null and every live-binding/submission flag
false. Final health remains clean and bridge idle/error0.

This is a known-state observation of initialized service records, not a
stable object-lifetime proof or remote property readback. Object pointers
10004368..10004548 and descriptor backings around10006940..100070a4 lie below
the existing monitor's10008ee0 start. Do not follow them through that API or
relax its range. A separate fixed bounded SRAM snapshot, with allocation and
replacement semantics checked, is required to resolve peer handles and wire
property IDs. No host-provided pointer traversal is warranted.

## Root is not intrinsically exempt from object lifetime rules

The live root slot10004368 contains context10003f60, peer-handle word00314000,
parent0, catalog markerffffffff, model word0, child head10004388 and no
listener/sibling pointers in the captured snapshot. This looks like the
expected root structure but does not establish permanent allocation.

Actual stock unlink10081f1a checks object+8 only to decide whether to unlink
from a parent's child list. When that parent is zero it still unlocks the
context, calls recursive child cleanup10081eec, then tail-calls object
destruction10081ec4. There is no parentless/root exemption in this routine.
The context constructor100821e6 also explicitly clears context+250 before
proxy initialization. Thus root-only reads cannot simply assume a permanent
pointer/handle across teardown or reinitialization.

`tests/test_root_object_unlink_execution.py` executes the actual unlink
instructions for parentless root and another slot, modeling only lock/unlock
and destructor leaves. Both reach cleanup and free in the exact order,
restore SP, and write only the bounded8-byte stack. **2 passed in0.09s**.
This proves the routine's behavior if called, not that a particular disconnect
or model-change caller actually destroys the root. Caller/lifetime coverage
must determine when that happens; no real object was unlinked or modified.

## Concrete root replacement path and invalidation ordering

Pinned raw evidence `spifi-device-registration-raw.txt` identifies a direct
unlink call at1008336a inside100832da. After collector100823cc returns
nonnegative, the block loads context+250, destroys the old root if nonzero,
then calls10081db4(context, parent=0, word from stack+0xc). It publishes the
allocator result at1008337a, including NULL. Allocation failure yields-9;
a negative collector result bypasses replacement and preserves the pointer.
The stack word is passed as the constructor argument; this block alone does
not establish its upstream provenance or the external event invoking this path.

`tests/test_root_replacement_execution.py` executes actual stock instructions
10083356..10083392 with collector/destructor/allocator leaves modeled. Twelve
cases cover absent/present old root, allocation failure, same-address reuse,
different-address replacement, and collector failure. Together with the two
unlink tests: **14 passed in0.18s**. This is bounded block execution, not a
whole-call, concurrency, or live-device proof. The modeled allocator deliberately
includes reuse to test caller handling; it does not prove actual allocator policy.

The old root pointer remains published during destruction and allocation;
watching only context+250 for a changed value cannot safely invalidate cached
bindings. In particular, successful same-address replacement can leave the
pointer value unchanged, and allocation failure occurs after old-root teardown.
An installed lifetime gate must revoke affected bindings before destruction,
exclude concurrent reads through that interval, and only reauthorize after
fresh identity/descriptor validation. A post-store hook alone is insufficient.
This finds a concrete hook-order requirement, not complete lifetime coverage:
caller event classification, other mutation paths and synchronization remain open.

The restart check still enumerated USB1/100 (0e41:5064); no new USB epoch or
firmware health result is inferred from that enumeration alone. This work sent
no diagnostic commands, DSP frames, firmware writes, or software resets.

## Root initializer callers and earlier remote-lifetime boundary

Primary and secondary pinned BL/B.W scan finds this direct chain:
1008038c ->10086a7c; 10086a82 ->100884bc; 100884c0 ->1008339a;
1008339e ->100832da. Exact BL bytes are regression checked in
`tests/test_root_initializer_execution.py`. Saved decompilation in
`message-adapter-registration.txt` places the first call after storage/context
initialization and before the event-processing startup sequence.
`property-cache-subscription-callers.txt` shows100884bc builds the service
objects/descriptors after1008339a. This supports an initialization path, not a
claim that Bluetooth disconnect invokes it. The scan does not exclude computed
calls, alternative entries, or runtime code changes.

The new test also executes the entire stock100832da initializer with modeled
context, registration, source selection, sender, collector and object leaves.
Eight scenarios cover invalid argument, missing context, registration failure,
source failure, send failure, collector failure, allocation failure and success.
It checks the registered reply buffer's first-byte value2, reply word transfer into
the constructor argument, sender argument geometry, cancellation, return codes,
48-byte bounded stack, callee-saved registers and root publication. The remote
reply value and all leaf outcomes are synthetic, not observed DSP behavior.

Crucially, send occurs before collect and before local teardown. A collector
failure leaves the old local root published after a send has already occurred;
the test cannot establish whether the peer changed state. Consequently an
invalidation hook solely at1008336a is too late to cover possible remote changes.
Invalidate/exclude custom reads before this initialization operation can send,
and keep them disabled on ambiguous send/collect failures. Do not re-enable on
unchanged local pointers or on completion of the local destructor alone.

Additional observed stock error behavior: source-selection failure returns
without the matching flag-clear call, whereas send failure clears the flag and
cancels registration. This is stock control flow with modeled leaf failure,
not proof that the failure is reachable on healthy hardware; no stock patch is
proposed. The tests plus the prior replacement/unlink cases pass (23 total).
Installed lifetime guards and complete runtime mutation coverage remain open.

## Composed offline initializer guard

`tests/root_lifetime_guard_probe.c` now calls the existing real C policy
revocation under saved PRIMASK before invoking stock100832da. It restores the
incoming mask before stock code, never alters stock arguments/results, and has
no success-path re-enable. Invalid arguments also conservatively revoke policy.
The probe does not free objects, cancel peer requests or change stock firmware.
`root_lifetime_guard_probe.ld` uses synthetic test code/state addresses; these
are not installed allocation authority or a packaged entry patch.

The composed Unicorn test executes compiled ARM guard code and actual stock
initializer instructions, modeling only the stock service leaves. The matrix is
eight outcomes x eight guard choices (unguarded plus all seven read phases) x
two entry PRIMASK values =128 cases. Every reached leaf checks prior revocation
and original interrupt mask. All224 policy-state bytes are checked: count and
bindings/result erased, burned/request IDs and timing preserved, SEND_FAILED
sticky and all other phases DISCONNECTED. Every guest state write occurs with
PRIMASK set; guest stack writes are bounded to48 bytes unguarded and80 guarded.
SP, callee-saved registers, root publication and stock outcomes remain checked.
No relocations or undefined link symbols remain in the test ELF.

Together with the direct caller-chain test and native stale-submission/reply
revocation test: **130 passed in0.91s**. This proves composed synchronous behavior
under modeled leaves, not interrupt interleavings, stock task-stack capacity,
NMI/HardFault exclusion, complete mutator coverage, safe epoch re-opening, or
hardware acceptance. The guard remains offline, and a live read policy remains
empty until those integration requirements are met.

## Composed model-change entry interception

`tests/test_model_lifetime_execution.py` links the existing
`reader_model_hook_probe.S` entry patch with the actual C revocation helper,
then executes the patch, interceptor, displaced prologue and entire stock
10082bd4 body. Stock source/registration/send/collect/rebuild leaves are modeled;
the model sender's internal teardown is still supported by separate static
evidence, not executed by this test. `model_lifetime_guard_probe.ld` uses
synthetic addresses and is not an installable candidate.

The32-case matrix covers eight outcomes with/without interception and both
PRIMASK states. Context-zero returns-4 without custom revocation, matching the
interceptor's exact owning-context filter. Descriptor rejection, source error,
registration error, send error, collect error, rebuild error and success all
revoke the target context before any reached leaf and preserve stock results.
Guest custom-state writes require PRIMASK=1; original mask, SP and saved
registers are restored. The patched four-byte entry reaches the existing
interceptor and correctly replays the displaced stock prologue. Combined with
the initializer matrix/caller scan: **161 passed in1.15s** after sharing the
real C revoke helper between the probes.

The model-ID write at object+16 happens before10082b38 reconstruction. With
a modeled rebuild failure, stock returns the error but leaves the new model ID
published. A model-ID match must therefore not authorize policy reopening;
it says nothing about successful child/descriptor reconstruction. The guard
stays revoked on every outcome and never changes stock model behavior.

Neither permanent revocation nor this one mutator hook meets the eventual
preset-control requirement. Fresh-generation reconstruction/re-enable, other
mutators, concurrent reply/submission exclusion, installed layout/stack costs,
and hardware acceptance remain required. No live model change or flash was sent.

## Root guard integrated into the offline session-reader build

`build_ahb_state_probe.sh --with-root-lifetime` now includes
`reader_root_hook_probe.S` in the combined session-reader variant. Its four-byte
patch targets100832da, preserves r0-r3/r12/LR, calls the combined reader's real
`tt_probe_policy_revoke`, restores those registers, replays the exact stock
prologue, then resumes at100832de. There is no new policy state, mock revoke
helper, automatic reopening, or device-facing address argument.

Two independent builds produced identical sections. Relative to session-core,
reader-bank code increases from852 to872 bytes (20-byte interception), plus a
four-byte patch at the stock entry. Near code2944, AHB state836 and experimental
AHB code2806 are unchanged. The patch branch, helper/veneer resolution, replay,
resume, initialized state and relocation/undefined-symbol checks pass. The
existing session-core deterministic-link regression also passes: **2 tests in
32.78s**, four builds total. All existing address ceilings remain enforced.

Initial linking hit an empty `.shared_flush` file-offset underflow. Giving
that section its explicit intended load address AT(0x1402e180) resolved it;
the existing session-core byte-size/identity/ABI regression still passes.
This is an offline linker-layout correction, not permission to write SPIFI.

This variant builds on the historical session-core probe, not the currently
installed AHW1/DTX1/SWV1 diagnostic candidate. It is neither packaged nor live
validated, and its experimental AHB code still needs hardware acceptance.
The composed standalone guard tests prove synchronous semantics; this new test
proves combined linkage, not execution of the whole integrated reader. Full
active-policy provenance/reconstruction, concurrent ownership and final candidate
assembly remain open before a live DSP property request is authorized.

## Actual combined root patch/session revocation execution

The deterministic combined-root test now loads the built near code, reader code,
AHB executable code and initialized state into Unicorn, executes from patched
100832da, and stops at stock resume100832de. No revocation helper is mocked.
Seventy-two cases cover pristine startup plus seven read phases with published
counts0/1/16/17/ffffffff under both initial PRIMASK values.

For active sessions, exact whole-bank comparison proves policy/count/result
revocation, cookie and transaction-journal preservation, preserved used IDs and
timing, sticky SEND_FAILED, and no unexpected AHB code/state changes. Corrupt
counts clear publication without walking policy storage. Guest state writes
occur only masked, guest stack writes fit80 bytes, original arguments/saved
registers/LR and mask are intact at resume, and the replayed prologue produces
the exact24-byte stock stack frame.

Unlike the earlier minimal standalone helper, the actual combined session
helper preserves the untouched UNBOUND/IDLE/no-IDs/count0 startup case. This
is intentional: a normal boot's root initializer must not consume the first
host OPEN. The test verifies that special case without allowing an already-used
session to reopen. Private journal field symbols are compiler-split; the test
resolves/checks their contiguous addresses rather than assuming an aggregate
symbol exists.

Fresh double-build/link plus all72 integrated cases pass: **1 test in17.93s**.
This closes execution coverage for the integrated entry guard through stock
resume. It does not execute the full combined asynchronous reader, establish
physical AHB instruction-fetch behavior, or satisfy live binding/reopen gates.
No device requests, reset or flash occurred during this verification.

## Fixed priority policy removes host-selected identities

`firmware/tt-priority-control-policy.h` now composes the first useful policy
without introducing any host-provided object or property identity. It accepts
only a trusted nonzero Root peer handle and publishes exactly five scalar
bindings with wire IDs `2,5,6,7,3`, corresponding to MainOutL, MainOutR,
Ampout, Headphone and GuitEnable. Construction failure leaves both the prior
records and count unchanged. Existing revocation still clears every published
field and terminally closes an already-used session.

The Rust `PriorityControl` enum has the identical selector/wire-ID mapping and
requires phase COMPLETE, error zero and value bits exactly zero or one. The
native C test proves all five emitted 16-byte frames and out-of-range denial;
six focused Rust tests and strict Clippy pass. This closes the arbitrary-policy
surface but not provenance: the builder must only run after a fresh successful
Root/service reconstruction, under common exclusion with the installed entry
guard. It is not called by packaged firmware, and no device operation occurred.

## Initial-generation activation is now linked and executed offline

The exact stock call at `0x10086a82` invokes the complete service initializer
`0x100884bc`; its signed result is consumed at `0x10086a86`. The combined
reader now replaces only that four-byte BL with a near trampoline to
`tt_probe_service_init_and_policy`. The wrapper calls the original initializer
first, preserves its exact result, and attempts publication only for a
nonnegative result while holding the reader's PRIMASK exclusion.

Activation requires a completely pristine UNBOUND/IDLE session, zero journal
and IDs, equality between context Root and service-record Root pointers, a
parentless Root with marker `0xffffffff`, a nonzero peer handle, exact fixed
descriptor storage `0x10006940`, count eight, and all eight Root descriptors
matching the repeated live snapshot's keys, tags, padding and sequential wire
IDs. A used or CLOSED session can never republish or reopen. The pre-call Root
entry hook still revokes before any peer send or local replacement.

`test_initial_priority_policy.py` executes the linked patch, trampoline and
actual compiled wrapper. Success publishes exactly the five expected records;
negative stock return, descriptor corruption, used session and descriptor
pointer mismatch preserve an empty policy and the stock return. The established
72-case integrated revocation matrix still passes after the new deterministic
patch/link integration. This closes initial policy generation provenance
offline; packaged execution, physical AHB acceptance and live DSP readback
remain separate gates. No device request or firmware write occurred.
