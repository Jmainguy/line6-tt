#!/bin/sh
set -eu

tt_bin=${LINE6_TT_BIN:-/usr/local/bin/line6-tt}
tt_agent=${LINE6_TT_AGENT:-/usr/local/lib/line6-tt/interface-agent-v13.bin}
tt_profile=${LINE6_TT_PROFILE:-"${HOME}/.config/line6-tt/default-profile.json"}
tt_agent_sha=1969bb44289511fa369ad82f2b4eccf4a9f7ac9073dd8b10fb0e9af504bb4a6e

# Profile validation is deliberately first and performs no USB access.
"${tt_bin}" interface-profile-validate "${tt_profile}"

# This is a post-reboot session: require loader-idle state and load the exact
# v13 image.  An unknown resident agent is never prepared or reused because
# v11/v12 contain a live-disproven worker-stack placement.
"${tt_bin}" agent-start "${tt_agent}" --confirm-sha256 "${tt_agent_sha}"
"${tt_bin}" agent-interface-tone-status
"${tt_bin}" agent-interface-prepare

exec "${tt_bin}" interface-profile-apply "${tt_profile}" --confirm-volatile-write
