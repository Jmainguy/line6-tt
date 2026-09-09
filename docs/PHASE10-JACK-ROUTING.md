# Phase 10 Linux JACK routing

The Linux client can create a fixed, volatile direct-monitor graph from one
AMPLIFi TT USB capture channel to the TT USB playback pair. It accepts only
`FL` or `FR` as the capture source and `left`, `right`, or `stereo` as the
destination. Ports must resolve uniquely and contain the AMPLIFi TT client
name; arbitrary JACK port names and shell fragments are not accepted.

Creating the route requires `--confirm-feedback-risk`. This matters because a
pre-existing analog or software loopback can turn a capture-to-playback route
into loud feedback. Removing the same exact connections does not require the
confirmation flag and treats already-absent connections as success.

```sh
line6-tt route-direct-monitor --capture FL --destination stereo --confirm-feedback-risk
line6-tt unroute-direct-monitor --capture FL --destination stereo
```

This is host-side monitoring through PipeWire/JACK, not an internal TT DSP
route and not evidence of independent access to every physical output. With
stock USB descriptors, the host sees one stereo capture pair and one stereo
playback pair at 48 kHz. The TT headphone output can monitor that playback
pair, but Main, Amp, RCA and optical independence remains a firmware-routing
research question.

The first live bounded run created exactly the two documented FL-to-playback
connections while headphones were attached and every other TT analog cable was
disconnected. A simultaneous 7.98-second guitar capture measured approximately
-12.7 dBFS RMS on both channels with 0.9923 correlation. Five samples per
channel approached full scale, so the run proves routing and signal presence
but not a calibrated unclipped operating level. The command then removed both
connections and the graph verified them absent. Physical headphone audibility
is recorded only after explicit user confirmation.

That first run was quarantined after USB playback later became inaudible until
a TT restart. Subsequent disassembly found the concrete cause: the v11/v12
agent worker stack overlapped the stock USB playback descriptors. V13 moves the
stack into the audited loader window. On v13, an attended 20-second clean
direct-monitor session was then live-accepted: the user heard clean guitar,
cleanup removed both JACK edges before restoring the firmware journal, and
post-session USB left/right playback remained correct. This clears the bounded
workflow; it does not authorize a persistent or unattended feedback-capable
route.

## Guarded clean-monitor session

`packaging/line6-tt-clean-monitor-session.sh` validates its fixed
capture/destination choices, loads only the exact-hash v13 agent, prepares its
worker, enables clean mode, and creates the JACK edges. EXIT, HUP, INT and TERM
all funnel through cleanup in the safer order: remove the host graph first,
then restore the firmware journal. A route failure also restores clean mode.

The default session is bounded to 20 seconds.
`LINE6_TT_SESSION_SECONDS` accepts only a positive integer. This is
intentionally an attended session tool rather than a persistent service because
an unattended capture-to-output edge has an avoidable feedback hazard.
