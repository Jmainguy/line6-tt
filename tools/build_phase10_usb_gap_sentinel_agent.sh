#!/bin/sh
set -eu
out=${1:?usage: build_phase10_usb_gap_sentinel_agent.sh OUTPUT_DIRECTORY}
repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
mkdir -p "$out"
common="--target=armv7em-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding -fno-builtin -fno-unwind-tables -fno-asynchronous-unwind-tables -Wall -Wextra -Werror -I$repo_dir/firmware"
# shellcheck disable=SC2086
clang $common -c "$repo_dir/firmware/phase10-usb-gap-sentinel-agent.c" -o "$out/sentinel.o"
ld.lld --fatal-warnings -T "$repo_dir/tests/phase10-usb-gap-sentinel-agent.ld" "$out/sentinel.o" -o "$out/sentinel.elf"
llvm-objcopy -O binary "$out/sentinel.elf" "$out/sentinel.bin"
llvm-objdump -d "$out/sentinel.elf" > "$out/disassembly.txt"
sha256sum "$out/sentinel.bin" > "$out/sha256.txt"
