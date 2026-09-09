#!/usr/bin/env bash
set -euo pipefail

repo_dir=$(cd "$(dirname "$0")/.." && pwd)
build_dir="$repo_dir/evidence/derived/firmware/phase2/monitor-host-build"
mkdir -p "$build_dir"

clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -c \
  "$repo_dir/firmware/phase2-monitor-host.S" -o "$build_dir/phase2-monitor-host.o"
ld.lld -T "$repo_dir/firmware/phase2-monitor-host.ld" \
  "$build_dir/phase2-monitor-host.o" -o "$build_dir/phase2-monitor-host.elf"
llvm-objcopy --dump-section .hook="$build_dir/hook.bin" \
  --dump-section .veneer="$build_dir/veneer.bin" \
  --dump-section .payload="$build_dir/payload.bin" \
  "$build_dir/phase2-monitor-host.elf"
llvm-objdump -d "$build_dir/phase2-monitor-host.elf" \
  > "$build_dir/disassembly.txt"
llvm-readelf -S -s "$build_dir/phase2-monitor-host.elf" \
  > "$build_dir/sections-and-symbols.txt"
sha256sum "$build_dir"/{hook,veneer,payload}.bin \
  > "$build_dir/component-sha256.txt"

# Independently disassemble the complete stock callback from the exact sparse
# primary input.  The binary wrapper only gives LLVM a code section; adjust-vma
# restores the audited runtime address in the listing.
dd if="$repo_dir/evidence/derived/firmware/phase2/image0-primary.bin" \
  of="$build_dir/stock-handler.bin" bs=1 skip=$((0x29fc)) count=$((0xb2)) status=none
llvm-objcopy -I binary -O elf32-littlearm \
  --rename-section .data=.text,alloc,load,readonly,code \
  "$build_dir/stock-handler.bin" "$build_dir/stock-handler.elf"
llvm-objdump -d --triple=thumbv7m-none-eabi --adjust-vma=0x100029fc \
  "$build_dir/stock-handler.elf" > "$build_dir/stock-handler-disassembly.txt"
