#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
build_dir=${1:?usage: build_phase10_agent_loader_v2.sh OUTPUT_DIRECTORY}
mkdir -p "$build_dir"
common=(--target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -flto -ffreestanding
  -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables)
clang "${common[@]}" -DTT_AGENT_COMMAND_OUT_V2 -fstack-usage \
  -c "$repo_dir/firmware/phase6-agent-loader.c" -o "$build_dir/loader.o"
clang "${common[@]}" -fno-lto -c "$repo_dir/firmware/tt-crc32.c" -o "$build_dir/crc.o"
ld.lld -T "$repo_dir/tests/phase6-agent-loader.ld" \
  "$build_dir/loader.o" "$build_dir/crc.o" -o "$build_dir/loader.elf"
llvm-objcopy --dump-section .loader_code="$build_dir/loader.bin" \
  --dump-section .loader_state="$build_dir/loader-state.bin" "$build_dir/loader.elf"
llvm-readelf -S -s -r "$build_dir/loader.elf" > "$build_dir/loader-layout.txt"
llvm-objdump -d "$build_dir/loader.elf" > "$build_dir/loader-disassembly.txt"
sha256sum "$build_dir/loader.bin" "$build_dir/loader-state.bin" > "$build_dir/component-sha256.txt"
clang -std=c17 -O2 -Wall -Wextra -Werror \
  "$repo_dir/tests/phase10_agent_loader_v2_host_test.c" \
  "$repo_dir/firmware/tt-crc32.c" -o "$build_dir/host-test-v2"
"$build_dir/host-test-v2"
