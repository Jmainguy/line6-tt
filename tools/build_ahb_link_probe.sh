#!/usr/bin/env bash
# Offline experiment. No packaging, USB access, or device writes.
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
build_dir=$(mktemp -d /tmp/tt-ahb-link-probe.XXXXXX)
common=(--target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz
  -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables
  -fno-asynchronous-unwind-tables -I "$repo_dir/firmware")
clang "${common[@]}" -c "$repo_dir/tests/read_lifecycle_arm_probe.c" -o "$build_dir/lifecycle.o"
clang "${common[@]}" -c "$repo_dir/tests/ahb_extension_link_probe.S" -o "$build_dir/entry.o"
ld.lld --fatal-warnings -T "$repo_dir/tests/ahb_extension_link_probe.ld" \
  "$build_dir/entry.o" "$build_dir/lifecycle.o" -o "$build_dir/probe.elf"
llvm-objcopy --dump-section .probe_entry="$build_dir/entry.bin" \
  --dump-section .extension="$build_dir/extension.bin" "$build_dir/probe.elf"
llvm-objdump -d "$build_dir/probe.elf" > "$build_dir/disassembly.txt"
llvm-readelf -S -s -r "$build_dir/probe.elf" > "$build_dir/layout.txt"
sha256sum "$build_dir/entry.bin" "$build_dir/extension.bin"
echo "Offline link probe: $build_dir"
