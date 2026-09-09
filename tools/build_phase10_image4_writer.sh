#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
out=${1:?usage: build_phase10_image4_writer.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
common=(--target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding
  -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables
  -Wall -Wextra -Werror -I "$repo_dir/firmware")
clang "${common[@]}" -c "$repo_dir/firmware/phase10-image4-writer-agent.c" -o "$out/writer.o"
clang "${common[@]}" -c "$repo_dir/firmware/tt-crc32.c" -o "$out/crc.o"
ld.lld --fatal-warnings -T "$repo_dir/tests/phase10-image4-writer-agent.ld" "$out/writer.o" "$out/crc.o" -o "$out/writer.elf"
llvm-objcopy -O binary "$out/writer.elf" "$out/writer.bin"
llvm-readelf -S -s -r "$out/writer.elf" > "$out/layout.txt"
llvm-objdump -d "$out/writer.elf" > "$out/disassembly.txt"
cc -std=c11 -Wall -Wextra -Werror "$repo_dir/tests/phase10_image4_writer_agent_host_test.c" \
  "$repo_dir/firmware/tt-crc32.c" -o "$out/host-test"
"$out/host-test" "$repo_dir/evidence/derived/firmware/phase10/sharc-pben-query-tmf-v1/image-04-decoded.bin"
sha256sum "$out/writer.bin"
