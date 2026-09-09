#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
out=${1:?usage: build_phase8_model_worker.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding \
  -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -Wall -Wextra -Werror -I "$repo_dir/firmware" \
  -c "$repo_dir/firmware/phase8-model-worker-agent.c" -o "$out/worker.o"
ld.lld --fatal-warnings -T "$repo_dir/tests/phase8-model-worker-agent.ld" \
  "$out/worker.o" -o "$out/worker.elf"
llvm-objcopy -O binary "$out/worker.elf" "$out/worker.bin"
llvm-readelf -S -s -r "$out/worker.elf" > "$out/layout.txt"
llvm-objdump -d "$out/worker.elf" > "$out/disassembly.txt"
sha256sum "$out/worker.bin"
