#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
out=${1:?usage: build_phase9_clean_session.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding \
  -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -Wall -Wextra -Werror -I "$repo_dir/firmware" \
  -c "$repo_dir/firmware/phase9-clean-session-agent.c" -o "$out/clean.o"
ld.lld --fatal-warnings -T "$repo_dir/tests/phase9-clean-session-agent.ld" \
  "$out/clean.o" -o "$out/clean.elf"
llvm-objcopy -O binary "$out/clean.elf" "$out/clean.bin"
llvm-readelf -S -s -r "$out/clean.elf" > "$out/layout.txt"
llvm-objdump -d "$out/clean.elf" > "$out/disassembly.txt"
sha256sum "$out/clean.bin"
