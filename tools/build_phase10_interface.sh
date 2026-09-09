#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
out=${1:?usage: build_phase10_interface.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
common=(--target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding
  -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables
  -Wall -Wextra -Werror -I "$repo_dir/firmware")
clang "${common[@]}" -c "$repo_dir/firmware/phase10-interface-agent.c" -o "$out/interface.o"
clang "${common[@]}" -c "$repo_dir/firmware/phase10-control-core.c" -o "$out/core.o"
ld.lld --fatal-warnings -T "$repo_dir/tests/phase10-interface-agent.ld" \
  "$out/interface.o" "$out/core.o" -o "$out/interface.elf"
llvm-objcopy -O binary "$out/interface.elf" "$out/interface.bin"
llvm-readelf -S -s -r "$out/interface.elf" > "$out/layout.txt"
llvm-objdump -d "$out/interface.elf" > "$out/disassembly.txt"
sha256sum "$out/interface.bin"
