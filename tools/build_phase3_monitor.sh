#!/usr/bin/env bash
set -euo pipefail

repo_dir=$(cd "$(dirname "$0")/.." && pwd)
build_dir="$repo_dir/evidence/derived/firmware/phase3/monitor-build"
mkdir -p "$build_dir"

clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -c \
  "$repo_dir/firmware/phase3-monitor-host.S" -o "$build_dir/phase3-monitor-host.o"
clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding \
  -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -fstack-usage \
  -c "$repo_dir/firmware/phase3-monitor.c" -o "$build_dir/phase3-monitor.o"
ld.lld -T "$repo_dir/firmware/phase3-monitor-host.ld" \
  "$build_dir/phase3-monitor-host.o" "$build_dir/phase3-monitor.o" \
  -o "$build_dir/phase3-monitor.elf"
llvm-objcopy --dump-section .hook="$build_dir/hook.bin" \
  --dump-section .veneer="$build_dir/veneer.bin" \
  --dump-section .payload="$build_dir/payload.bin" \
  "$build_dir/phase3-monitor.elf"
llvm-objdump -d "$build_dir/phase3-monitor.elf" > "$build_dir/disassembly.txt"
llvm-readelf -S -s "$build_dir/phase3-monitor.elf" > "$build_dir/sections-and-symbols.txt"
sha256sum "$build_dir"/{hook,veneer,payload}.bin > "$build_dir/component-sha256.txt"

clang -std=c17 -O2 -Wall -Wextra -Werror \
  "$repo_dir/tests/phase3_monitor_host_test.c" -o "$build_dir/phase3-monitor-host-test"
"$build_dir/phase3-monitor-host-test" > "$build_dir/protocol-vectors.txt"
