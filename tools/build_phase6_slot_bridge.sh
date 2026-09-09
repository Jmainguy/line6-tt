#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
build_dir="${TT_BRIDGE_BUILD_DIR:-$repo_dir/evidence/derived/firmware/phase6/slot-bridge-build}"
case "${TT_BRIDGE_COMPILE_ONLY:-0}" in
  0|1) ;;
  *) echo "TT_BRIDGE_COMPILE_ONLY must be 0 or 1" >&2; exit 1 ;;
esac
mkdir -p "$build_dir"
common=(--target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -flto -ffreestanding -DPHASE6_SHARED_CRC
  -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables)
case "${TT_AHB_MONITOR_EXPERIMENT:-0}" in
  0) ;;
  1) common+=(-DPHASE3_AHB_MONITOR) ;;
  *) echo "TT_AHB_MONITOR_EXPERIMENT must be 0 or 1" >&2; exit 1 ;;
esac
case "${TT_TASK_SNAPSHOT_EXPERIMENT:-0}" in
  0) ;;
  1) common+=(-DPHASE6_TASK_SNAPSHOT_EXPERIMENT) ;;
  *) echo "TT_TASK_SNAPSHOT_EXPERIMENT must be 0 or 1" >&2; exit 1 ;;
esac
case "${TT_FLASH_METADATA_EXPERIMENT:-0}" in
  0) ;;
  1) common+=(-DPHASE6_FLASH_METADATA_EXPERIMENT) ;;
  *) echo "TT_FLASH_METADATA_EXPERIMENT must be 0 or 1" >&2; exit 1 ;;
esac
case "${TT_FLASH_PAGE_EXPERIMENT:-0}" in
  0) ;;
  1) common+=(-DPHASE6_FLASH_PAGE_EXPERIMENT) ;;
  *) echo "TT_FLASH_PAGE_EXPERIMENT must be 0 or 1" >&2; exit 1 ;;
esac
case "${TT_AHB_WORD_EXPERIMENT:-0}" in
  0) ;;
  1) common+=(-DPHASE6_AHB_WORD_EXPERIMENT) ;;
  *) echo "TT_AHB_WORD_EXPERIMENT must be 0 or 1" >&2; exit 1 ;;
esac
case "${TT_DSP_TX_EXPERIMENT:-0}" in
  0) ;;
  1) common+=(-DPHASE6_DSP_TX_EXPERIMENT) ;;
  *) echo "TT_DSP_TX_EXPERIMENT must be 0 or 1" >&2; exit 1 ;;
esac
case "${TT_SERVICE_WORD_EXPERIMENT:-0}" in
  0) ;;
  1) common+=(-DPHASE6_SERVICE_WORD_EXPERIMENT) ;;
  *) echo "TT_SERVICE_WORD_EXPERIMENT must be 0 or 1" >&2; exit 1 ;;
esac
case "${TT_CALLBACK_WORD_EXPERIMENT:-0}" in
  0) ;;
  1) common+=(-DPHASE6_CALLBACK_WORD_EXPERIMENT) ;;
  *) echo "TT_CALLBACK_WORD_EXPERIMENT must be 0 or 1" >&2; exit 1 ;;
esac
case "${TT_BLUETOOTH_WORD_EXPERIMENT:-0}" in
  0) ;;
  1) common+=(-DPHASE6_BLUETOOTH_WORD_EXPERIMENT) ;;
  *) echo "TT_BLUETOOTH_WORD_EXPERIMENT must be 0 or 1" >&2; exit 1 ;;
esac
clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -c \
  "$repo_dir/firmware/phase6-slot-bridge-host.S" -o "$build_dir/host.o"
clang "${common[@]}" -fstack-usage -c "$repo_dir/firmware/phase3-monitor.c" -o "$build_dir/monitor.o"
clang "${common[@]}" -fstack-usage -c "$repo_dir/firmware/phase6-slot-bridge.c" -o "$build_dir/bridge.o"
clang "${common[@]}" -fno-lto -fstack-usage -c "$repo_dir/firmware/tt-crc32.c" -o "$build_dir/crc.o"
if [[ "${TT_BRIDGE_COMPILE_ONLY:-0}" == 0 ]]; then
ld.lld -T "$repo_dir/firmware/phase6-slot-bridge-host.ld" \
  "$build_dir/host.o" "$build_dir/monitor.o" "$build_dir/bridge.o" "$build_dir/crc.o" -o "$build_dir/bridge.elf"
llvm-objcopy --dump-section .hook="$build_dir/hook.bin" \
  --dump-section .payload="$build_dir/payload.bin" "$build_dir/bridge.elf"
llvm-objdump -d "$build_dir/bridge.elf" > "$build_dir/disassembly.txt"
llvm-readelf -S -s "$build_dir/bridge.elf" > "$build_dir/sections-and-symbols.txt"
if llvm-readelf -S "$build_dir/bridge.elf" | grep -Eq '\.(rodata|data|bss)(\.|[[:space:]])'; then
  echo "unpackaged allocatable data section in bridge ELF" >&2
  exit 1
fi
sha256sum "$build_dir"/{hook,payload}.bin > "$build_dir/component-sha256.txt"
fi
clang -std=c17 -O2 -Wall -Wextra -Werror \
  "$repo_dir/tests/phase6_slot_bridge_host_test.c" -o "$build_dir/host-test"
"$build_dir/host-test"
clang -DPHASE6_SHARED_CRC -std=c17 -O2 -Wall -Wextra -Werror \
  "$repo_dir/tests/phase3_monitor_host_test.c" -o "$build_dir/monitor-host-test"
"$build_dir/monitor-host-test"
