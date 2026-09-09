#!/bin/sh
set -eu

project_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
bin_dir=${XDG_BIN_HOME:-"${HOME}/.local/bin"}
applications_dir=${XDG_DATA_HOME:-"${HOME}/.local/share"}/applications

test -x "$project_root/target/release/line6-tt"
test -x "$project_root/target/release/line6-tt-control"
install -d "$bin_dir" "$applications_dir"
install -m 0755 "$project_root/target/release/line6-tt" "$bin_dir/line6-tt"
install -m 0755 "$project_root/target/release/line6-tt-control" "$bin_dir/line6-tt-control"
install -m 0644 "$project_root/packaging/line6-tt-control.desktop" "$applications_dir/line6-tt-control.desktop"
printf 'installed_cli=%s\ninstalled_gui=%s\ninstalled_desktop=%s\n' \
  "$bin_dir/line6-tt" "$bin_dir/line6-tt-control" "$applications_dir/line6-tt-control.desktop"
