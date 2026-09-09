#!/bin/sh
set -eu

tt_bin=${LINE6_TT_BIN:-/usr/local/bin/line6-tt}
tt_agent=${LINE6_TT_AGENT:-/usr/local/lib/line6-tt/interface-agent-v13.bin}
capture=${LINE6_TT_CAPTURE:-FL}
destination=${LINE6_TT_DESTINATION:-stereo}
duration=${LINE6_TT_SESSION_SECONDS:-20}
agent_sha=1969bb44289511fa369ad82f2b4eccf4a9f7ac9073dd8b10fb0e9af504bb4a6e
clean_active=false
route_active=false

cleanup() {
    saved_status=$?
    trap - EXIT HUP INT TERM
    if [ "$route_active" = true ]; then
        "$tt_bin" unroute-direct-monitor --capture "$capture" --destination "$destination" || saved_status=1
    fi
    if [ "$clean_active" = true ]; then
        "$tt_bin" agent-interface-clean-restore --confirm-volatile-write || saved_status=1
    fi
    exit "$saved_status"
}

trap cleanup EXIT HUP INT TERM
case "$capture" in FL|FR) ;; *) echo "LINE6_TT_CAPTURE must be FL or FR" >&2; exit 2;; esac
case "$destination" in left|right|stereo) ;; *) echo "LINE6_TT_DESTINATION must be left, right, or stereo" >&2; exit 2;; esac
case "$duration" in ''|*[!0-9]*|0) echo "LINE6_TT_SESSION_SECONDS must be a positive integer" >&2; exit 2;; esac

# Intended for a fresh post-reboot session. Unknown resident agents fail closed
# at agent-start; v11/v12 are never reused or prepared.
"$tt_bin" agent-start "$tt_agent" --confirm-sha256 "$agent_sha"
"$tt_bin" agent-interface-tone-status
"$tt_bin" agent-interface-prepare
"$tt_bin" agent-interface-clean-enable --confirm-volatile-write
clean_active=true
"$tt_bin" route-direct-monitor --capture "$capture" --destination "$destination" --confirm-feedback-risk
route_active=true

echo "clean_monitor=active capture=$capture destination=$destination seconds=$duration"
sleep "$duration"
