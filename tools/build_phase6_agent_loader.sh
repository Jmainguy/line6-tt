#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
build_dir="${TT_AGENT_BUILD_DIR:-$repo_dir/evidence/derived/firmware/phase6/agent-loader-build}"
mkdir -p "$build_dir"
common=(--target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -flto -ffreestanding
  -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables)
clang "${common[@]}" -fstack-usage -c "$repo_dir/firmware/phase6-agent-loader.c" -o "$build_dir/loader.o"
clang "${common[@]}" -fno-lto -c "$repo_dir/firmware/tt-crc32.c" -o "$build_dir/crc.o"
ld.lld -T "$repo_dir/tests/phase6-agent-loader.ld" "$build_dir/loader.o" "$build_dir/crc.o" -o "$build_dir/loader.elf"
llvm-objcopy --dump-section .loader_code="$build_dir/loader.bin" \
  --dump-section .loader_state="$build_dir/loader-state.bin" "$build_dir/loader.elf"
clang "${common[@]}" -fstack-usage -c "$repo_dir/firmware/phase6-noop-agent.c" -o "$build_dir/agent.o"
ld.lld -T "$repo_dir/tests/phase6-noop-agent.ld" "$build_dir/agent.o" -o "$build_dir/agent.elf"
llvm-objcopy --dump-section .agent="$build_dir/noop-agent.bin" "$build_dir/agent.elf"
clang "${common[@]}" -fstack-usage -c "$repo_dir/firmware/phase6-discovery-agent.c" -o "$build_dir/discovery-agent.o"
ld.lld -T "$repo_dir/tests/phase6-discovery-agent.ld" "$build_dir/discovery-agent.o" -o "$build_dir/discovery-agent.elf"
llvm-objcopy --dump-section .agent="$build_dir/discovery-agent.bin" "$build_dir/discovery-agent.elf"
llvm-readelf -S -s "$build_dir/loader.elf" > "$build_dir/loader-sections.txt"
llvm-objdump -d "$build_dir/loader.elf" > "$build_dir/loader-disassembly.txt"
llvm-objdump -d "$build_dir/agent.elf" > "$build_dir/agent-disassembly.txt"
llvm-objdump -d "$build_dir/discovery-agent.elf" > "$build_dir/discovery-agent-disassembly.txt"
sha256sum "$build_dir"/{loader.bin,loader-state.bin,noop-agent.bin,discovery-agent.bin} > "$build_dir/component-sha256.txt"
clang -std=c17 -O2 -Wall -Wextra -Werror "$repo_dir/tests/phase6_agent_loader_host_test.c" \
  "$repo_dir/firmware/tt-crc32.c" -o "$build_dir/host-test"
"$build_dir/host-test"
clang -std=c17 -O2 -Wall -Wextra -Werror "$repo_dir/tests/phase10_agent_loader_v2_host_test.c" \
  "$repo_dir/firmware/tt-crc32.c" -o "$build_dir/host-test-v2"
"$build_dir/host-test-v2"
