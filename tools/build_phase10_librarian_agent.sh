#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
out=${1:?usage: build_phase10_librarian_agent.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
common=(--target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding
  -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables
  -Wall -Wextra -Werror -I "$repo_dir/firmware")
clang "${common[@]}" -c "$repo_dir/firmware/phase10-librarian-agent.c" -o "$out/librarian.o"
clang "${common[@]}" -c "$repo_dir/firmware/tt-crc32.c" -o "$out/crc.o"
ld.lld --fatal-warnings -T "$repo_dir/tests/phase10-librarian-agent.ld" \
  "$out/librarian.o" "$out/crc.o" -o "$out/librarian.elf"
llvm-objcopy -O binary "$out/librarian.elf" "$out/librarian.bin"
llvm-readelf -S -s -r "$out/librarian.elf" > "$out/layout.txt"
llvm-objdump -d "$out/librarian.elf" > "$out/disassembly.txt"
cc -std=c11 -Wall -Wextra -Werror -pthread "$repo_dir/tests/phase10_librarian_agent_host_test.c" -o "$out/host-test"
"$out/host-test"
sha256sum "$out/librarian.bin"
