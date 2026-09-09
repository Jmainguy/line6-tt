#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
out=${1:-"$repo_dir/evidence/derived/firmware/phase10/i2c-address-probe-v1"}
mkdir -p "$out"
common=(--target=arm-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding -fno-builtin -fno-unwind-tables -fno-asynchronous-unwind-tables -I"$repo_dir/firmware")
clang "${common[@]}" -fstack-usage -c "$repo_dir/firmware/phase10-i2c-address-probe-agent.c" -o "$out/agent.o"
ld.lld -T "$repo_dir/tests/phase10-i2c-address-probe-agent.ld" "$out/agent.o" -o "$out/agent.elf"
llvm-objcopy --dump-section .agent="$out/i2c-address-probe-agent.bin" "$out/agent.elf"
llvm-objdump -d "$out/agent.elf" > "$out/disassembly.txt"
sha256sum "$out/i2c-address-probe-agent.bin" > "$out/sha256.txt"
