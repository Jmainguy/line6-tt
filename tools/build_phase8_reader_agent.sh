#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
out=${1:?usage: build_phase8_reader_agent.sh OUTPUT_DIRECTORY}
profile=${2:-root}
mkdir -p "$out"
python3 "$repo_dir/tools/generate_phase8_reader_manifest.py" "$out/phase8-reader-stock-manifest.h"
cflags=(--target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding
  -fno-builtin -fno-stack-protector -fno-unwind-tables
  -fno-asynchronous-unwind-tables -Wall -Wextra -Werror
  -I "$repo_dir/firmware" -I "$out")
if [[ "$profile" == pben ]]; then
  cflags+=(-DTT_RATE_PROFILE -DTT_SYSTEM_PROFILE -DTT_PBEN_PROFILE)
elif [[ "$profile" == system ]]; then
  cflags+=(-DTT_RATE_PROFILE -DTT_SYSTEM_PROFILE)
elif [[ "$profile" == rate ]]; then
  cflags+=(-DTT_RATE_PROFILE)
elif [[ "$profile" == guitar ]]; then
  cflags+=(-DTT_GUITAR_PROFILE)
elif [[ "$profile" != root ]]; then
  echo "unknown Phase 8 reader profile: $profile" >&2
  exit 2
fi
clang "${cflags[@]}" -c "$repo_dir/firmware/phase8-reader-agent.c" -o "$out/phase8-reader-agent.o"
clang "${cflags[@]}" -c "$repo_dir/firmware/tt-transient-patch.c" -o "$out/tt-transient-patch.o"
clang "${cflags[@]}" -c "$repo_dir/tests/read_lifecycle_arm_probe.c" -o "$out/lifecycle.o"
clang "${cflags[@]}" -c "$repo_dir/tests/reply_dispatch_arm_probe.c" -o "$out/reply.o"
for source in frame_hook_helpers_probe.c; do
  clang "${cflags[@]}" -c "$repo_dir/tests/$source" -o "$out/${source%_probe.c}.o"
done
for source in frame_hook_abi_probe.S frame_hook_trampoline_probe.S request_id_hook_probe.S; do
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -DTT_REAL_ADMISSION_HELPERS \
    -c "$repo_dir/tests/$source" -o "$out/${source%_probe.S}.o"
done
if [[ "$profile" == rate || "$profile" == system || "$profile" == pben ]]; then
  clang "${cflags[@]}" -c "$repo_dir/tests/rate_query_arm_probe.c" -o "$out/read_policy.o"
else
  clang "${cflags[@]}" -DTT_SERIALIZED_READER -c "$repo_dir/tests/read_policy_arm_probe.c" -o "$out/read_policy.o"
fi
clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -DTT_REAL_REPLY_HELPER \
  -c "$repo_dir/tests/reply_hook_abi_probe.S" -o "$out/reply_hook.o"
for source in reader_close_hook_probe.S reader_model_hook_probe.S; do
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -c "$repo_dir/tests/$source" \
    -o "$out/${source%_probe.S}.o"
done
clang "${cflags[@]}" -c "$repo_dir/tests/read_snapshot_arm_probe.c" -o "$out/read_snapshot.o"
if [[ "$profile" != rate && "$profile" != system && "$profile" != pben ]]; then
  clang "${cflags[@]}" -DTT_SERIALIZED_READER -c "$repo_dir/tests/read_kick_arm_probe.c" -o "$out/read_kick.o"
fi
ld.lld --fatal-warnings -T "$repo_dir/tests/phase8-reader-agent.ld" "$out"/*.o -o "$out/reader-agent.elf"
llvm-objcopy -O binary "$out/reader-agent.elf" "$out/reader-agent.bin"
llvm-readelf -S -s -r "$out/reader-agent.elf" > "$out/layout.txt"
llvm-objdump -d "$out/reader-agent.elf" > "$out/disassembly.txt"
sha256sum "$out/reader-agent.bin"
