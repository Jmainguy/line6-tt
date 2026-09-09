# Phase 10 v12 cold-start worker fix

> Superseded for live use by v13.  Live preparation still produced A+D because
> the inherited worker stack overlapped stock USB playback descriptors.  See
> `PHASE10-V13-STACK-COLLISION-FIX.md`.

V11 created and started its persistent scheduler worker from inside the first
mutating EP0 request. A live cold-start clean-enable timed out before returning
its queue acknowledgement and left the TT at A+D with controls unresponsive.
This is a scheduler-order race: the newly runnable worker can enter the long
model/property transaction while the USB handler still owes its response.

V12 adds fixed command `0x17f`. It creates an idle worker and returns `P10W`,
status and task ID without publishing a command epoch. Every host mutation must
first receive status zero and task ID 1..15 from this command. Mutation queueing
no longer calls the task constructor and fails closed with status 12 when no
prepared worker exists. Repeated preparation is idempotent.

The linked-ARM regression explicitly proves that arm+queue before preparation
returns `P10Q` status 12, creates no task and performs no property write. It
then proves preparation creates task 13, a repeated preparation does not create
another task, and the existing mutation/compensation/restoration suite passes.

Two builds are byte-identical, 5,000 bytes, relocation-free and inside the
7,168-byte loader window. Candidate SHA-256:

`bbe75be23c372a684931186de5c243ab532e51a5029894a0c184703b24e96601`

Live gate after a normal restart:

1. confirm no old agent;
2. load the exact v12 hash;
3. issue preparation and verify the idle task before arm/queue;
4. verify USB left/right playback still works;
5. enable clean, verify USB playback and guitar monitoring, then restore;
6. require zero errors, empty journals and responsive controls.
