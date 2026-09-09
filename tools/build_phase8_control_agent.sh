#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
output_dir="${1:-$repo_dir/evidence/derived/firmware/phase8/control-agent-v3}"
common=(--target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -flto
  -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables
  -fno-asynchronous-unwind-tables)
for build in build1 build2; do
  build_dir="$output_dir/$build"
  mkdir -p "$build_dir"
  clang "${common[@]}" -fstack-usage -I"$repo_dir/firmware" -c \
    "$repo_dir/firmware/phase8-control-agent.c" -o "$build_dir/agent.o"
  clang "${common[@]}" -fstack-usage -I"$repo_dir/firmware" -c \
    "$repo_dir/firmware/phase8-control-core.c" -o "$build_dir/core.o"
  ld.lld -T "$repo_dir/tests/phase8-control-agent.ld" \
    "$build_dir/agent.o" "$build_dir/core.o" -o "$build_dir/control-agent.elf"
  llvm-objcopy --dump-section .agent="$build_dir/control-agent.bin" \
    "$build_dir/control-agent.elf"
  llvm-objdump -d "$build_dir/control-agent.elf" > "$build_dir/disassembly.txt"
  llvm-readelf -S -s "$build_dir/control-agent.elf" > "$build_dir/sections.txt"
done
cmp "$output_dir/build1/control-agent.bin" "$output_dir/build2/control-agent.bin"
sha256sum "$output_dir"/build{1,2}/control-agent.bin
