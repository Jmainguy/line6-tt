#!/usr/bin/env bash
set -euo pipefail

repo_dir=$(cd "$(dirname "$0")/.." && pwd)
out_dir=${1:-/tmp/line6tt-wine-harness}
mkdir -p "$out_dir"

x86_64-w64-mingw32-gcc -Wall -Wextra -O2 -shared -nostdlib \
  -I/usr/x86_64-w64-mingw32/sys-root/mingw/include/ddk \
  -Wl,--subsystem,native -Wl,--entry,DriverEntry \
  -o "$out_dir/line6tt_wine_shim.sys" \
  "$repo_dir/tools/wine_shim/line6tt_wine_shim.c" -lntoskrnl -lhal
i686-w64-mingw32-gcc -O2 -Wall -Wextra \
  -o "$out_dir/wine_interposer_probe.exe" \
  "$repo_dir/tools/wine_interposer_probe.c"
i686-w64-mingw32-gcc -O2 -Wall -Wextra -shared \
  -o "$out_dir/wine_interposer_fix.dll" \
  "$repo_dir/tools/wine_interposer_fix.c"
i686-w64-mingw32-gcc -O2 -Wall -Wextra -municode \
  -o "$out_dir/wine_inject_launch.exe" \
  "$repo_dir/tools/wine_inject_launch.c"
x86_64-w64-mingw32-gcc -O2 -Wall -Wextra \
  -o "$out_dir/wine_ioctl_log.exe" \
  "$repo_dir/tools/wine_ioctl_log.c" -lsetupapi

printf '%s\n' "$out_dir"
