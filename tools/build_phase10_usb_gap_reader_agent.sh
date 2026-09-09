#!/bin/sh
set -eu
out=${1:?usage: build_phase10_usb_gap_reader_agent.sh OUTPUT_DIRECTORY}
repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
mkdir -p "$out"
common="--target=armv7em-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding -fno-builtin -fno-unwind-tables -fno-asynchronous-unwind-tables -Wall -Wextra -Werror -I$repo_dir/firmware"
# shellcheck disable=SC2086
clang $common -c "$repo_dir/firmware/phase10-usb-gap-reader-agent.c" -o "$out/reader.o"
ld.lld --fatal-warnings -T "$repo_dir/tests/phase10-usb-gap-reader-agent.ld" "$out/reader.o" -o "$out/reader.elf"
llvm-objcopy -O binary "$out/reader.elf" "$out/reader.bin"
llvm-objdump -d "$out/reader.elf" > "$out/disassembly.txt"
sha256sum "$out/reader.bin" > "$out/sha256.txt"
