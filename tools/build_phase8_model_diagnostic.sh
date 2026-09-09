#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
out=${1:?usage: build_phase8_model_diagnostic.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding \
  -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -Wall -Wextra -Werror -I "$repo_dir/firmware" \
  -c "$repo_dir/firmware/phase8-model-diagnostic-agent.c" -o "$out/diagnostic.o"
ld.lld --fatal-warnings -T "$repo_dir/tests/phase8-model-diagnostic-agent.ld" \
  "$out/diagnostic.o" -o "$out/diagnostic.elf"
llvm-objcopy -O binary "$out/diagnostic.elf" "$out/diagnostic.bin"
llvm-readelf -S -s -r "$out/diagnostic.elf" > "$out/layout.txt"
llvm-objdump -d "$out/diagnostic.elf" > "$out/disassembly.txt"
sha256sum "$out/diagnostic.bin"
