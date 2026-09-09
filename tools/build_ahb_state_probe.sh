#!/usr/bin/env bash
# Offline-only relink of the real bridge. No image/envelope packaging or USB.
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
case "${TT_REPLY_COUNT_GUARD:-0}" in
  0|1) ;;
  *) echo 'TT_REPLY_COUNT_GUARD must be 0 or 1' >&2; exit 2 ;;
esac
with_reply=0
split_reader=0
with_admission=0
with_ring=0
with_policy=0
with_id_hook=0
reply_source=owned_reply_arm_probe
with_reply_hook=0
with_ahb_code=0
with_session_core=0
with_root_lifetime=0
with_live_diagnostics=0
with_setup_observer=0
with_vendor_hook=0
with_cancel_task=0
with_event_pump=0
with_submission=0
with_completion=0
with_usb_gap_flush=0
with_completion_ack=0
with_flush_capture=0
with_flush_capture_task=0
with_bound_retire_guard=0
with_completion_retire_task=0
with_spifi_flush=0
with_flash_metadata=0
with_metadata_adapter=0
with_metadata_entry=0
with_metadata_guard=0
with_metadata_result=0
with_metadata_branch=0
with_metadata_lower=0
with_metadata_hook=0
with_metadata_publication=0
with_metadata_descriptor=0
with_metadata_observer=0
with_metadata_transmit=0
with_metadata_task_account=0
with_metadata_task_io=0
with_metadata_task_entry=0
with_metadata_flush_spifi=0
with_metadata_lifecycle=0
with_in_attribution=0
with_out_attribution=0
with_task_loop=0
with_task_tail=0
with_private_event=0
with_private_cancel=0
with_finish_terminal=0
with_cancel_lease=0
with_reset_lease=0
with_shared_submission=0
shared_submission_flags=()
with_shared_flush=0
shared_flush_flags=()
with_shared_controller=0
shared_controller_flags=()
metadata_flags=()
link_flags=()
retire_entry_flags=()
reader_flags=()
link_script="$repo_dir/tests/phase6-ahb-state-link-probe.ld"
if [[ "${1:-}" == --with-live-diagnostics-reset-lease ]]; then
  with_reset_lease=1
  set -- --with-live-diagnostics-cancel-lease "${@:2}"
fi
if [[ "${1:-}" == --with-live-diagnostics-cancel-lease ]]; then
  with_cancel_lease=1
  set -- --with-live-diagnostics-finish-terminal "${@:2}"
fi
if [[ "${1:-}" == --with-live-diagnostics-finish-terminal ]]; then
  with_finish_terminal=1
  set -- --with-live-diagnostics-private-cancel "${@:2}"
fi
if [[ "${1:-}" == --with-live-diagnostics-private-cancel ]]; then
  with_private_cancel=1
  set -- --with-live-diagnostics-private-event "${@:2}"
fi
if [[ "${1:-}" == --with-live-diagnostics-private-event ]]; then
  with_private_event=1
  set -- --with-live-diagnostics-task-tail "${@:2}"
fi
if [[ "${1:-}" == --with-live-diagnostics-task-tail ]]; then
  with_task_tail=1
  set -- --with-live-diagnostics-task-loop "${@:2}"
fi
if [[ "${1:-}" == --with-live-diagnostics-task-loop ]]; then
  with_task_loop=1
  set -- --with-live-diagnostics-lifecycle "${@:2}"
fi
if [[ "${1:-}" == --with-live-diagnostics-lifecycle ]]; then
  with_live_diagnostics=1
  with_root_lifetime=1
  with_out_attribution=1
  set -- --with-spifi-in-attribution "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-in-attribution ]]; then
  with_in_attribution=1
  set -- --with-spifi-metadata-lifecycle-shared-core "${@:2}"
fi
if [[ "${1:-}" == --with-live-diagnostics-completion ]]; then
  with_live_diagnostics=1
  with_root_lifetime=1
  set -- --with-completion "${@:2}"
fi
if [[ "${1:-}" == --with-live-diagnostics-submission ]]; then
  with_live_diagnostics=1
  with_root_lifetime=1
  set -- --with-submission "${@:2}"
fi
if [[ "${1:-}" == --with-live-diagnostics ]]; then
  with_live_diagnostics=1
  set -- --with-root-lifetime "${@:2}"
fi
if [[ "${1:-}" == --with-root-lifetime ]]; then
  with_root_lifetime=1
  set -- --with-session-core "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-metadata-lifecycle-shared-core ]]; then
  with_shared_controller=1
  shared_controller_flags=(-DTT_SHARED_CONTROLLER_IDLE=1)
  set -- --with-spifi-metadata-lifecycle-shared-flush "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-metadata-lifecycle-shared-flush ]]; then
  with_shared_flush=1
  shared_flush_flags=(-DTT_SHARED_FLUSH_STEP=1)
  set -- --with-spifi-metadata-lifecycle-shared "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-metadata-lifecycle-shared ]]; then
  with_shared_submission=1
  shared_submission_flags=(-DTT_SHARED_SUBMISSION_VALID=1)
  set -- --with-spifi-metadata-lifecycle "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-metadata-lifecycle ]]; then
  with_metadata_lifecycle=1
  set -- --with-spifi-metadata-flush "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-metadata-flush ]]; then
  with_metadata_flush_spifi=1
  set -- --with-spifi-metadata-task-entry "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-metadata-task-entry ]]; then
  with_metadata_task_entry=1
  set -- --with-spifi-metadata-task-io "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-metadata-task-io ]]; then
  with_metadata_task_io=1
  set -- --with-spifi-metadata-task-account "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-metadata-task-account ]]; then
  with_metadata_task_account=1
  set -- --with-spifi-metadata-transmit "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-metadata-transmit ]]; then
  with_metadata_transmit=1
  set -- --with-spifi-metadata-observer "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-metadata-observer ]]; then
  with_metadata_observer=1
  set -- --with-ram-metadata-descriptor "${@:2}"
fi
if [[ "${1:-}" == --with-ram-metadata-descriptor ]]; then
  with_metadata_descriptor=1
  set -- --with-ram-metadata-publication "${@:2}"
fi
if [[ "${1:-}" == --with-ram-metadata-publication ]]; then
  with_metadata_publication=1
  metadata_flags=(-DTT_METADATA_PUBLICATION)
  set -- --with-ram-metadata-hook "${@:2}"
fi
if [[ "${1:-}" == --with-ram-metadata-hook ]]; then
  with_metadata_hook=1
  set -- --with-ram-metadata-lower "${@:2}"
fi
if [[ "${1:-}" == --with-ram-metadata-lower ]]; then
  with_metadata_lower=1
  set -- --with-ram-metadata-branch "${@:2}"
fi
if [[ "${1:-}" == --with-ram-metadata-branch ]]; then
  with_metadata_branch=1
  set -- --with-ram-metadata-result "${@:2}"
fi
if [[ "${1:-}" == --with-ram-metadata-result ]]; then
  with_metadata_result=1
  set -- --with-ram-metadata-guard "${@:2}"
fi
if [[ "${1:-}" == --with-ram-metadata-guard ]]; then
  with_metadata_guard=1
  set -- --with-ram-metadata-entry "${@:2}"
fi
if [[ "${1:-}" == --with-ram-metadata-entry ]]; then
  with_metadata_entry=1
  set -- --with-ram-metadata-adapter "${@:2}"
fi
if [[ "${1:-}" == --with-ram-metadata-adapter ]]; then
  with_metadata_adapter=1
  set -- --with-ram-flash-metadata "${@:2}"
fi
if [[ "${1:-}" == --with-ram-flash-metadata ]]; then
  with_flash_metadata=1
  link_flags=(--defsym=TT_METADATA_AHB=1)
  if (( with_metadata_publication )); then link_flags+=(--defsym=TT_METADATA_PUBLICATION=1); fi
  if (( with_metadata_flush_spifi )); then link_flags+=(--defsym=TT_METADATA_FLUSH_SPIFI=1); fi
  set -- --with-completion-retire-task "${@:2}"
fi
if [[ "${1:-}" == --with-flash-metadata ]]; then
  with_flash_metadata=1
  set -- --with-spifi-flush "${@:2}"
fi
if [[ "${1:-}" == --with-spifi-flush ]]; then
  with_spifi_flush=1
  link_flags=(--defsym=TT_SPIFI_FLUSH=1)
  set -- --with-completion-retire-task "${@:2}"
fi
if [[ "${1:-}" == --with-completion-retire-task ]]; then
  with_completion_retire_task=1
  set -- --with-bound-retire-guard "${@:2}"
fi
if [[ "${1:-}" == --with-bound-retire-guard ]]; then
  with_bound_retire_guard=1
  retire_entry_flags=(-DTT_RETIRE_TARGET=tt_probe_event_retire_guard)
  set -- --with-flush-capture-task "${@:2}"
fi
if [[ "${1:-}" == --with-flush-capture-task ]]; then
  with_flush_capture_task=1
  set -- --with-flush-capture "${@:2}"
fi
if [[ "${1:-}" == --with-flush-capture ]]; then
  with_flush_capture=1
  set -- --with-completion-ack "${@:2}"
fi
if [[ "${1:-}" == --with-completion-ack ]]; then
  with_completion_ack=1
  set -- --with-usb-gap-flush "${@:2}"
fi
if [[ "${1:-}" == --with-usb-gap-flush ]]; then
  with_usb_gap_flush=1
  set -- --with-completion "${@:2}"
fi
if [[ "${1:-}" == --with-completion ]]; then
  with_completion=1
  set -- --with-submission "${@:2}"
fi
case "${1:-}" in
  '') with_lifecycle=0 ;;
  --with-lifecycle) with_lifecycle=1 ;;
  --with-reply) with_lifecycle=1; with_reply=1 ;;
  --split-reader) with_lifecycle=1; with_reply=1; split_reader=1
    link_script="$repo_dir/tests/phase6-split-reader-link-probe.ld" ;;
  --with-admission) with_lifecycle=1; with_reply=1; split_reader=1; with_admission=1
    link_script="$repo_dir/tests/phase6-split-reader-link-probe.ld" ;;
  --with-ring) with_lifecycle=1; with_reply=1; split_reader=1; with_admission=1; with_ring=1
    link_script="$repo_dir/tests/phase6-split-reader-link-probe.ld" ;;
  --with-policy) with_lifecycle=1; with_reply=1; split_reader=1; with_admission=1; with_policy=1
    link_script="$repo_dir/tests/phase6-split-reader-link-probe.ld" ;;
  --with-id-hook) with_lifecycle=1; with_reply=1; split_reader=1; with_admission=1; with_policy=1; with_id_hook=1
    link_script="$repo_dir/tests/phase6-split-reader-link-probe.ld" ;;
  --with-borrowed-reply) with_lifecycle=1; with_reply=1; split_reader=1; with_admission=1; with_policy=1; with_id_hook=1
    reply_source=borrowed_reply_arm_probe
    link_script="$repo_dir/tests/phase6-split-reader-link-probe.ld" ;;
  --with-reply-hook) with_lifecycle=1; with_reply=1; split_reader=1; with_admission=1; with_policy=1; with_id_hook=1; with_reply_hook=1
    reply_source=reply_dispatch_arm_probe
    link_script="$repo_dir/tests/phase6-split-reader-link-probe.ld" ;;
  --with-ahb-code) with_lifecycle=1; with_reply=1; split_reader=1; with_admission=1; with_policy=1; with_id_hook=1; with_reply_hook=1; with_ahb_code=1
    reply_source=reply_dispatch_arm_probe
    link_script="$repo_dir/tests/phase6-ahb-code-link-probe.ld" ;;
  --with-session-core|--with-setup-observer|--with-vendor-hook|--with-cancel-task|--with-event-pump|--with-submission) with_lifecycle=1; with_reply=1; split_reader=1; with_admission=1; with_policy=1; with_id_hook=1; with_reply_hook=1; with_ahb_code=1; with_session_core=1
    if [[ "$1" != --with-session-core ]]; then with_setup_observer=1; fi
    if [[ "$1" == --with-vendor-hook || "$1" == --with-cancel-task ]]; then with_vendor_hook=1; fi
    if [[ "$1" == --with-cancel-task ]]; then with_cancel_task=1; fi
    if [[ "$1" == --with-event-pump || "$1" == --with-submission ]]; then with_vendor_hook=1; with_cancel_task=1; with_event_pump=1; fi
    if [[ "$1" == --with-submission ]]; then with_submission=1; fi
    reply_source=reply_dispatch_arm_probe
    link_script="$repo_dir/tests/phase6-ahb-code-link-probe.ld" ;;
  *) echo 'usage: build_ahb_state_probe.sh [--with-lifecycle|--with-reply|--split-reader|--with-admission|--with-ring|--with-policy|--with-id-hook|--with-borrowed-reply|--with-reply-hook|--with-ahb-code|--with-session-core|--with-setup-observer|--with-vendor-hook|--with-cancel-task|--with-event-pump|--with-submission]' >&2; exit 2 ;;
esac
if (( $# > 1 )); then exit 2; fi
case "${TT_STALE_SOFTWARE_ROUTE:-0}" in
  0) ;;
  1) if (( ! with_task_tail )); then echo 'stale route requires retained task-tail profile' >&2; exit 2; fi ;;
  *) echo 'TT_STALE_SOFTWARE_ROUTE must be 0 or 1' >&2; exit 2 ;;
esac
if [[ "${TT_REPLY_COUNT_GUARD:-0}" == 1 ]] && (( ! with_reply_hook || ! with_ahb_code )); then
  echo 'count guard requires an AHB reply-hook profile' >&2; exit 2
fi
if (( with_live_diagnostics && with_metadata_lifecycle )); then
  link_flags+=(--defsym=TT_RETAINED_LIFECYCLE=1)
fi
if (( with_private_event )); then link_flags+=(--defsym=TT_PRIVATE_EVENT=1); fi
if (( with_cancel_lease )); then link_flags+=(--defsym=TT_CANCEL_LEASE=1); fi
build_dir=$(mktemp -d "${TMPDIR:-/tmp}/tt-ahb-state-probe.XXXXXX")
if (( with_live_diagnostics )); then
  TT_BRIDGE_BUILD_DIR="$build_dir" TT_TASK_SNAPSHOT_EXPERIMENT=0 \
    TT_FLASH_METADATA_EXPERIMENT=0 TT_FLASH_PAGE_EXPERIMENT=0 \
    TT_AHB_WORD_EXPERIMENT=1 TT_DSP_TX_EXPERIMENT=1 TT_SERVICE_WORD_EXPERIMENT=1 \
    TT_AHB_MONITOR_EXPERIMENT=1 TT_BRIDGE_COMPILE_ONLY=1 \
    bash "$repo_dir/tools/build_phase6_slot_bridge.sh"
else
  TT_BRIDGE_BUILD_DIR="$build_dir" TT_TASK_SNAPSHOT_EXPERIMENT=1 \
    TT_AHB_MONITOR_EXPERIMENT=0 \
    bash "$repo_dir/tools/build_phase6_slot_bridge.sh"
fi
extra_objects=()
if (( with_completion_retire_task )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_completion_retire_task.c" -o "$build_dir/completion_retire_task.o"
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_completion_retire_entry.S" -o "$build_dir/completion_retire_entry.o"
  extra_objects+=("$build_dir/completion_retire_task.o" "$build_dir/completion_retire_entry.o")
fi
if (( with_bound_retire_guard )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" -DTT_BOUND_COMPLETIONS \
    -DTT_RETIRE_NAME=tt_probe_event_retire_guard '-DTT_RETIRE_SECTION=".event_retire_guard"' \
    -c "$repo_dir/tests/reader_event_retire.c" -o "$build_dir/event_retire_guard.o"
  extra_objects+=("$build_dir/event_retire_guard.o")
fi
if (( with_flush_capture_task )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_flush_capture_task.c" -o "$build_dir/flush_capture_task.o"
  extra_objects+=("$build_dir/flush_capture_task.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_flush_capture_entry.S" -o "$build_dir/flush_capture_entry.o"
  extra_objects+=("$build_dir/flush_capture_entry.o")
fi
if (( with_flush_capture )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_flush_capture_arm_probe.c" -o "$build_dir/flush_capture.o"
  extra_objects+=("$build_dir/flush_capture.o")
fi
if (( with_completion_ack )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_completion_ack_arm_probe.c" -o "$build_dir/completion_ack.o"
  extra_objects+=("$build_dir/completion_ack.o")
fi
if (( with_metadata_task_entry )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/metadata_task_entry.S" -o "$build_dir/metadata_task_entry.o"
  extra_objects+=("$build_dir/metadata_task_entry.o")
fi
if (( with_metadata_task_io )); then
  for part in task_start transmit_io; do
    clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
      -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
      -mno-unaligned-access \
      -c "$repo_dir/tests/metadata_${part}_probe.c" -o "$build_dir/metadata_${part}.o"
    extra_objects+=("$build_dir/metadata_${part}.o")
  done
fi
if (( with_metadata_task_account )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access \
    -c "$repo_dir/tests/metadata_task_account_arm_probe.c" -o "$build_dir/metadata_task_account.o"
  extra_objects+=("$build_dir/metadata_task_account.o")
fi
if (( with_metadata_transmit )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access \
    -c "$repo_dir/tests/metadata_transmit_arm_probe.c" -o "$build_dir/metadata_transmit.o"
  extra_objects+=("$build_dir/metadata_transmit.o")
fi
if (( with_metadata_observer )); then
  observer_flags=()
  if (( with_private_event )); then observer_flags=(-DTT_SHARED_SUBMISSION_VALID=1); fi
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage "${observer_flags[@]}" \
    -mno-unaligned-access -DTT_METADATA_OBSERVER_STATE \
    -c "$repo_dir/tests/metadata_prime_observer_arm_probe.c" -o "$build_dir/metadata_observer.o"
  extra_objects+=("$build_dir/metadata_observer.o")
fi
if (( with_metadata_descriptor )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -DTT_METADATA_DESCRIPTOR_SECTION \
    -c "$repo_dir/tests/metadata_descriptor_probe.c" -o "$build_dir/metadata_descriptor.o"
  extra_objects+=("$build_dir/metadata_descriptor.o")
fi
if (( with_metadata_publication )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -DTT_SETUP_BOOT_EPOCH=1 \
    -c "$repo_dir/tests/metadata_commit_probe.c" -o "$build_dir/metadata_commit.o"
  extra_objects+=("$build_dir/metadata_commit.o")
fi
if (( with_metadata_lower )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/flash_metadata_lower_entry.S" -o "$build_dir/metadata_lower.o"
  extra_objects+=("$build_dir/metadata_lower.o")
fi
if (( with_metadata_branch )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/flash_metadata_claim_branch.S" -o "$build_dir/metadata_branch.o"
  extra_objects+=("$build_dir/metadata_branch.o")
fi
if (( with_metadata_result )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -c "$repo_dir/tests/flash_metadata_result_probe.c" \
    -o "$build_dir/metadata_result.o"
  extra_objects+=("$build_dir/metadata_result.o")
fi
if (( with_metadata_guard )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -DTT_SETUP_BOOT_EPOCH=1 "${metadata_flags[@]}" \
    -c "$repo_dir/tests/flash_metadata_guard_probe.c" -o "$build_dir/metadata_guard.o"
  extra_objects+=("$build_dir/metadata_guard.o")
fi
if (( with_metadata_entry )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/flash_metadata_entry.S" -o "$build_dir/metadata_entry.o"
  extra_objects+=("$build_dir/metadata_entry.o")
fi
if (( with_metadata_adapter )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -c "$repo_dir/tests/flash_metadata_adapter_probe.c" \
    -o "$build_dir/metadata_adapter.o"
  extra_objects+=("$build_dir/metadata_adapter.o")
fi
if (( with_flash_metadata )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -c "$repo_dir/tests/flash_metadata_arm_probe.c" \
    -o "$build_dir/flash_metadata.o"
  extra_objects+=("$build_dir/flash_metadata.o")
fi
if (( with_usb_gap_flush )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz "${shared_flush_flags[@]}" \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_flush_arm_probe.c" -o "$build_dir/usb_gap_flush.o"
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_flush_entry.S" -o "$build_dir/usb_gap_flush_entry.o"
  extra_objects+=("$build_dir/usb_gap_flush.o" "$build_dir/usb_gap_flush_entry.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_flush_begin_arm_probe.c" -o "$build_dir/flush_begin.o"
  extra_objects+=("$build_dir/flush_begin.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_flush_begin_task.c" -o "$build_dir/flush_begin_task.o"
  extra_objects+=("$build_dir/flush_begin_task.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_flush_begin_entry.S" -o "$build_dir/flush_begin_entry.o"
  extra_objects+=("$build_dir/flush_begin_entry.o")
fi
if (( with_completion )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_completion_arm_probe.c" -o "$build_dir/completion.o"
  extra_objects+=("$build_dir/completion.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -I "$repo_dir/firmware" -c "$repo_dir/tests/reader_completion_ingress.c" -o "$build_dir/completion_ingress.o"
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_completion_ingress_entry.S" -o "$build_dir/completion_ingress_entry.o"
  extra_objects+=("$build_dir/completion_ingress.o" "$build_dir/completion_ingress_entry.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_event_router.S" -o "$build_dir/event_router.o"
  extra_objects+=("$build_dir/event_router.o")
fi
if (( with_submission )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_submission_arm_probe.c" -o "$build_dir/submission.o"
  extra_objects+=("$build_dir/submission.o")
fi
if (( with_event_pump )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_event_pump_arm_probe.c" -o "$build_dir/event_pump.o"
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_event_pump_entry.S" -o "$build_dir/event_pump_entry.o"
  extra_objects+=("$build_dir/event_pump.o" "$build_dir/event_pump_entry.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -c "$repo_dir/tests/reader_event_ingress.c" -o "$build_dir/event_ingress.o"
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_event_ingress_entry.S" -o "$build_dir/event_ingress_entry.o"
  extra_objects+=("$build_dir/event_ingress.o" "$build_dir/event_ingress_entry.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -I "$repo_dir/firmware" -c "$repo_dir/tests/reader_event_task.c" -o "$build_dir/event_task.o"
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_event_task_entry.S" -o "$build_dir/event_task_entry.o"
  extra_objects+=("$build_dir/event_task.o" "$build_dir/event_task_entry.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_event_frame_entry.S" -o "$build_dir/event_frame_entry.o"
  extra_objects+=("$build_dir/event_frame_entry.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -I "$repo_dir/firmware" -c "$repo_dir/tests/reader_event_retire.c" -o "$build_dir/event_retire.o"
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    "${retire_entry_flags[@]}" -c "$repo_dir/tests/reader_event_retire_entry.S" -o "$build_dir/event_retire_entry.o"
  extra_objects+=("$build_dir/event_retire.o" "$build_dir/event_retire_entry.o")
fi
if (( with_cancel_task )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -mno-unaligned-access -DTT_CANCEL_LOADABLE -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_cancel_task_arm_probe.c" -o "$build_dir/reader_cancel_task.o"
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_cancel_task_entry.S" -o "$build_dir/reader_cancel_task_entry.o"
  extra_objects+=("$build_dir/reader_cancel_task.o" "$build_dir/reader_cancel_task_entry.o")
fi
reset_flags=()
vendor_flags=()
if (( with_vendor_hook )); then
  vendor_flags+=(-DTT_LOWER_READER)
  if (( with_metadata_hook )); then vendor_flags+=(-DTT_METADATA_DISPATCH); fi
  # Base bridge build above remains untouched; replace only this offline ELF's
  # host object. payload.bin from the base build is NOT the combined artifact.
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    "${vendor_flags[@]}" -c "$repo_dir/firmware/phase6-slot-bridge-host.S" -o "$build_dir/host.o"
fi
if (( with_setup_observer )); then
  setup_epoch_flags=()
  if (( with_event_pump )); then setup_epoch_flags+=(-DTT_SETUP_BOOT_EPOCH=1); fi
  reset_flags+=(-DTT_SETUP_OBSERVER)
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -DTT_SETUP_LOADABLE -c "$repo_dir/tests/reader_setup_hook.S" -o "$build_dir/reader_setup_hook.o"
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fstack-usage \
    -DTT_SETUP_LOADABLE "${setup_epoch_flags[@]}" -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/reader_setup_arm_probe.c" -o "$build_dir/reader_setup.o"
  extra_objects+=("$build_dir/reader_setup_hook.o" "$build_dir/reader_setup.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    "${vendor_flags[@]}" -c "$repo_dir/tests/reader_vendor_entry.S" -o "$build_dir/reader_vendor_entry.o"
  extra_objects+=("$build_dir/reader_vendor_entry.o")
fi
if (( with_session_core )); then
  reader_flags+=(-DTT_SESSION_CORE -mno-unaligned-access)
  if (( with_reset_lease )); then reset_flags+=(-DTT_RESET_LEASE_GUARD); fi
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    "${reset_flags[@]}" -c "$repo_dir/tests/reader_usb_reset_hook.S" -o "$build_dir/reader_usb_reset_hook.o"
  extra_objects+=("$build_dir/reader_usb_reset_hook.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -fstack-usage -I "$repo_dir/firmware" \
    "${reader_flags[@]}" -c "$repo_dir/tests/reader_dispatch_arm_probe.c" -o "$build_dir/reader_dispatch.o"
  extra_objects+=("$build_dir/reader_dispatch.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -fstack-usage -I "$repo_dir/firmware" \
    "${reader_flags[@]}" -c "$repo_dir/tests/reader_cancel_arm_probe.c" -o "$build_dir/reader_cancel.o"
  extra_objects+=("$build_dir/reader_cancel.o")
fi
if (( with_ahb_code )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -fstack-usage -I "$repo_dir/firmware" \
    "${reader_flags[@]}" -c "$repo_dir/tests/reader_wire_arm_probe.c" -o "$build_dir/reader_wire.o"
  extra_objects+=("$build_dir/reader_wire.o")
fi
if (( with_reply_hook )); then
  if [[ "${TT_REPLY_COUNT_GUARD:-0}" == 1 ]]; then
    if (( ! with_ahb_code )); then
      echo 'count guard requires --with-ahb-code or a derived profile' >&2; exit 2
    fi
    clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
      -DTT_COMBINED_COUNT_GUARD -c "$repo_dir/tests/reply_count_guard_probe.S" -o "$build_dir/reply_count_guard.o"
    extra_objects+=("$build_dir/reply_count_guard.o")
  fi
  reader_flags+=(-DTT_SERIALIZED_READER)
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -DTT_REAL_REPLY_HELPER -c "$repo_dir/tests/reply_hook_abi_probe.S" -o "$build_dir/reply_hook.o"
  extra_objects+=("$build_dir/reply_hook.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_close_hook_probe.S" -o "$build_dir/reader_close_hook.o"
  extra_objects+=("$build_dir/reader_close_hook.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_model_hook_probe.S" -o "$build_dir/reader_model_hook.o"
  extra_objects+=("$build_dir/reader_model_hook.o")
  if (( with_root_lifetime )); then
    reader_flags+=(-DTT_INITIAL_PRIORITY_POLICY)
    if (( with_metadata_lifecycle )); then
      reader_flags+=(-DTT_PRIORITY_POLICY_LIFECYCLE -DTT_PRIORITY_POLICY_SPLIT)
    elif (( with_live_diagnostics )); then
      reader_flags+=(-DTT_PRIORITY_POLICY_NEAR)
    fi
    root_flags=()
    if (( with_live_diagnostics )); then root_flags+=(-DTT_ROOT_NEAR); fi
    clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
      "${root_flags[@]}" \
      -c "$repo_dir/tests/reader_root_hook_probe.S" -o "$build_dir/reader_root_hook.o"
    extra_objects+=("$build_dir/reader_root_hook.o")
    clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
      "${root_flags[@]}" -c "$repo_dir/tests/reader_service_policy_hook.S" -o "$build_dir/reader_service_policy_hook.o"
    extra_objects+=("$build_dir/reader_service_policy_hook.o")
  fi
  # Result adapter deliberately uses the remaining near-bank space.
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -fstack-usage -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/read_snapshot_arm_probe.c" -o "$build_dir/read_snapshot.o"
  extra_objects+=("$build_dir/read_snapshot.o")
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -fstack-usage -I "$repo_dir/firmware" \
    "${reader_flags[@]}" -c "$repo_dir/tests/read_kick_arm_probe.c" -o "$build_dir/read_kick.o"
  extra_objects+=("$build_dir/read_kick.o")
fi
if (( with_lifecycle )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -fstack-usage -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/read_lifecycle_arm_probe.c" -o "$build_dir/lifecycle.o"
  extra_objects+=("$build_dir/lifecycle.o")
fi
if (( with_reply )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -fstack-usage -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/$reply_source.c" -o "$build_dir/reply.o"
  extra_objects+=("$build_dir/reply.o")
fi
if (( with_admission )); then
  for source in frame_hook_abi_probe frame_hook_trampoline_probe; do
    clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
      -DTT_REAL_ADMISSION_HELPERS -c "$repo_dir/tests/$source.S" -o "$build_dir/$source.o"
    extra_objects+=("$build_dir/$source.o")
  done
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -fstack-usage -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/frame_hook_helpers_probe.c" -o "$build_dir/frame_helpers.o"
  extra_objects+=("$build_dir/frame_helpers.o")
fi
if (( with_ring )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -fstack-usage -I "$repo_dir/firmware" \
    -c "$repo_dir/tests/frame_ring_arm_probe.c" -o "$build_dir/frame_ring.o"
  extra_objects+=("$build_dir/frame_ring.o")
fi
if (( with_policy )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
    -fno-asynchronous-unwind-tables -fstack-usage -I "$repo_dir/firmware" \
    "${reader_flags[@]}" -c "$repo_dir/tests/read_policy_arm_probe.c" -o "$build_dir/read_policy.o"
  extra_objects+=("$build_dir/read_policy.o")
fi
if (( with_id_hook )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/request_id_hook_probe.S" -o "$build_dir/request_id_hook.o"
  extra_objects+=("$build_dir/request_id_hook.o")
fi
if (( with_metadata_lifecycle )); then
  for source in metadata_completion_arm_probe.c metadata_completion_route.S metadata_completion_patch.S \
      metadata_cancel_init_arm_probe.c metadata_cancel_init_entry.S metadata_cancel_flush_worker.S \
      metadata_cancel_retire_arm_probe.c metadata_status_capture_arm_probe.c metadata_status_capture_route.S metadata_stock_owner_gate.S \
      metadata_lifecycle_state.c metadata_takeover_arm_probe.c metadata_takeover_handoff.c metadata_out_status_arm_probe.c metadata_out_poll_arm_probe.c metadata_transfer_finish_arm_probe.c; do
    object="$build_dir/meta_lifecycle_${source%.*}.o"
    lifecycle_flags=()
    if [[ "$source" == metadata_cancel_retire_arm_probe.c ]] && (( with_private_cancel )); then
      lifecycle_flags+=(-DTT_TASK_PRIVATE_EVENT)
      if (( with_cancel_lease )); then lifecycle_flags+=(-DTT_CANCEL_LEASE_GUARD); fi
    fi
    if [[ "$source" == metadata_transfer_finish_arm_probe.c ]]; then
      lifecycle_flags=(-ffunction-sections -fno-inline-functions)
      if (( with_private_event )); then lifecycle_flags+=(-DTT_TASK_PRIVATE_EVENT); fi
    fi
    clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz "${shared_submission_flags[@]}" "${shared_flush_flags[@]}" "${shared_controller_flags[@]}" \
      -ffreestanding -fno-builtin -fno-stack-protector -mno-unaligned-access \
      -fstack-usage "${lifecycle_flags[@]}" -c "$repo_dir/tests/$source" -o "$object"
    extra_objects+=("$object")
  done
fi
if (( with_in_attribution )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    "${shared_submission_flags[@]}" -ffreestanding -fno-builtin -fno-stack-protector \
    -mno-unaligned-access -fstack-usage -Wall -Wextra -Werror \
    -c "$repo_dir/tests/metadata_in_attribution_arm.c" -o "$build_dir/meta_lifecycle_in_attribution.o"
  extra_objects+=("$build_dir/meta_lifecycle_in_attribution.o")
fi
if (( with_out_attribution )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -fno-stack-protector -mno-unaligned-access \
    -fstack-usage -Wall -Wextra -Werror \
    -c "$repo_dir/tests/metadata_out_attribution_arm.c" -o "$build_dir/meta_lifecycle_out_attribution.o"
  extra_objects+=("$build_dir/meta_lifecycle_out_attribution.o")
fi
if (( with_task_loop )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_task_loop_route.S" -o "$build_dir/meta_lifecycle_task_loop.o"
  extra_objects+=("$build_dir/meta_lifecycle_task_loop.o")
fi
if (( with_task_tail )); then
  if [[ "${TT_STALE_SOFTWARE_ROUTE:-0}" == 1 ]]; then
    clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
      -DTT_TAIL_NAME=tt_reader_task_stale -DTT_TAIL_SECTION=.task_stale_route \
      -DTT_TAIL_GUARD=tt_stale_software_guard \
      -c "$repo_dir/tests/reader_task_tail_route.S" -o "$build_dir/meta_lifecycle_stale_route.o"
    clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz -ffreestanding -fno-builtin \
      -I "$repo_dir/firmware" -DTT_RETIRE_STALE_SOFTWARE -DTT_BOUND_COMPLETIONS \
      -DTT_RETIRE_NAME=tt_stale_software_guard '-DTT_RETIRE_SECTION=".stale_software_guard"' \
      -c "$repo_dir/tests/reader_event_retire.c" -o "$build_dir/meta_lifecycle_stale_guard.o"
    extra_objects+=("$build_dir/meta_lifecycle_stale_route.o" "$build_dir/meta_lifecycle_stale_guard.o")
  fi
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/reader_task_tail_route.S" -o "$build_dir/meta_lifecycle_task_tail.o"
  extra_objects+=("$build_dir/meta_lifecycle_task_tail.o")
fi
if (( with_shared_submission )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -ffunction-sections -fstack-usage \
    -c "$repo_dir/tests/metadata_shared_submission.c" -o "$build_dir/meta_lifecycle_shared_validator.o"
  extra_objects+=("$build_dir/meta_lifecycle_shared_validator.o")
fi
if (( with_finish_terminal )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb \
    -c "$repo_dir/tests/metadata_finish_task_terminal.S" -o "$build_dir/meta_lifecycle_finish_terminal.o"
  extra_objects+=("$build_dir/meta_lifecycle_finish_terminal.o")
fi
if (( with_shared_flush )); then
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -ffunction-sections -fstack-usage \
    -c "$repo_dir/tests/metadata_shared_flush.c" -o "$build_dir/meta_lifecycle_shared_flush_policy.o"
  extra_objects+=("$build_dir/meta_lifecycle_shared_flush_policy.o")
fi
if (( with_shared_controller )); then
  link_flags+=(--defsym=TT_SHARED_CONTROLLER=1)
  clang --target=armv7m-none-eabi -mcpu=cortex-m3 -mthumb -Oz \
    -ffreestanding -fno-builtin -ffunction-sections -fstack-usage \
    -c "$repo_dir/tests/metadata_shared_controller.c" -o "$build_dir/meta_lifecycle_shared_controller.o"
  extra_objects+=("$build_dir/meta_lifecycle_shared_controller.o")
fi
ld.lld --fatal-warnings "${link_flags[@]}" -T "$link_script" \
  "$build_dir/host.o" "$build_dir/monitor.o" "$build_dir/bridge.o" "$build_dir/crc.o" \
  "${extra_objects[@]}" \
  -o "$build_dir/ahb-state.elf"
if (( with_shared_submission )); then
  llvm-objcopy --dump-section .shared_submission="$build_dir/shared-submission.bin" "$build_dir/ahb-state.elf"
fi
if (( with_shared_flush )); then
  llvm-objcopy --dump-section .shared_flush="$build_dir/shared-flush.bin" "$build_dir/ahb-state.elf"
fi
if (( with_shared_controller )); then
  llvm-objcopy --dump-section .shared_controller="$build_dir/shared-controller.bin" "$build_dir/ahb-state.elf"
fi
if (( with_metadata_lifecycle )); then
  lifecycle_dump_args=()
  for section in completion_patch completion_veneer completion_decision completion_route \
      cancel_init cancel_init_entry cancel_flush_worker cancel_retire status_patch status_veneer \
      status_capture status_route status_state takeover_state takeover_adapter takeover_handoff receive_gate_patch transmit_gate_patch stock_owner_veneer stock_owner_gate receive_return_patch transmit_return_patch stock_writer_state takeover_ack_state out_status_adapter out_owner_state out_observer_state out_poll_core out_poll_entry out_poll_util finish_core finish_checks finish_resolve finish_io out_status_state; do
    lifecycle_dump_args+=(--dump-section ".$section=$build_dir/lifecycle-$section.bin")
  done
  # The sparse ELF is large: load it once for all lifecycle sections.
  llvm-objcopy "${lifecycle_dump_args[@]}" "$build_dir/ahb-state.elf"
fi
if (( with_in_attribution )); then
  llvm-objcopy --dump-section .in_attribution="$build_dir/lifecycle-in_attribution.bin" "$build_dir/ahb-state.elf"
fi
if (( with_out_attribution )); then
  llvm-objcopy --dump-section .out_attribution="$build_dir/lifecycle-out_attribution.bin" "$build_dir/ahb-state.elf"
fi
if (( with_task_loop )); then
  llvm-objcopy --dump-section .task_loop_route="$build_dir/task-loop-route.bin" "$build_dir/ahb-state.elf"
fi
if (( with_task_tail )); then
  llvm-objcopy --dump-section .task_tail_route="$build_dir/task-tail-route.bin" "$build_dir/ahb-state.elf"
  if [[ "${TT_STALE_SOFTWARE_ROUTE:-0}" == 1 ]]; then
    llvm-objcopy --dump-section .task_stale_route="$build_dir/task-stale-route.bin" "$build_dir/ahb-state.elf"
    llvm-objcopy --dump-section .stale_software_guard="$build_dir/stale-software-guard.bin" "$build_dir/ahb-state.elf"
  fi
fi
if (( with_finish_terminal )); then
  llvm-objcopy --dump-section .finish_task_terminal="$build_dir/finish-task-terminal.bin" "$build_dir/ahb-state.elf"
fi
if (( with_reset_lease )); then
  llvm-objcopy --dump-section .reset_intercept="$build_dir/reset-intercept.bin" "$build_dir/ahb-state.elf"
fi
if (( with_metadata_task_entry )); then
  llvm-objcopy --dump-section .metadata_task_entry="$build_dir/metadata-task-entry.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-task-entry.bin"
fi
if (( with_metadata_task_io )); then
  llvm-objcopy --dump-section .metadata_task_start="$build_dir/metadata-task-start.bin" \
    --dump-section .metadata_io="$build_dir/metadata-io.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-task-start.bin" "$build_dir/metadata-io.bin"
fi
if (( with_metadata_task_account )); then
  llvm-objcopy --dump-section .metadata_task_account="$build_dir/metadata-task-account.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-task-account.bin"
fi
if (( with_metadata_transmit )); then
  llvm-objcopy --dump-section .metadata_transmit="$build_dir/metadata-transmit.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-transmit.bin"
fi
if (( with_metadata_observer )); then
  llvm-objcopy --dump-section .metadata_observer="$build_dir/metadata-observer.bin" \
    --dump-section .metadata_observer_state="$build_dir/metadata-observer-state.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-observer.bin" "$build_dir/metadata-observer-state.bin"
fi
if (( with_metadata_descriptor )); then
  llvm-objcopy --dump-section .metadata_descriptor="$build_dir/metadata-descriptor.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-descriptor.bin"
fi
if (( with_metadata_publication )); then
  llvm-objcopy --dump-section .metadata_commit="$build_dir/metadata-commit.bin" \
    --dump-section .metadata_publication="$build_dir/metadata-publication.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-commit.bin" "$build_dir/metadata-publication.bin"
fi
if (( with_metadata_lower )); then
  llvm-objcopy --dump-section .metadata_lower_entry="$build_dir/metadata-lower.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-lower.bin"
fi
if (( with_metadata_branch )); then
  llvm-objcopy --dump-section .metadata_claim_branch="$build_dir/metadata-branch.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-branch.bin"
fi
if (( with_metadata_result )); then
  llvm-objcopy --dump-section .metadata_result="$build_dir/metadata-result.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-result.bin"
fi
if (( with_metadata_guard )); then
  llvm-objcopy --dump-section .metadata_guard="$build_dir/metadata-guard.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-guard.bin"
fi
if (( with_metadata_entry )); then
  llvm-objcopy --dump-section .metadata_entry="$build_dir/metadata-entry.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-entry.bin"
fi
if (( with_metadata_adapter )); then
  llvm-objcopy --dump-section .metadata_adapter="$build_dir/metadata-adapter.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/metadata-adapter.bin"
fi
if (( with_flash_metadata )); then
  llvm-objcopy --dump-section .flash_metadata="$build_dir/flash-metadata.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/flash-metadata.bin"
fi
llvm-objcopy --dump-section .hook="$build_dir/ahb-hook.bin" \
  --dump-section .payload="$build_dir/ahb-code.bin" \
  --dump-section .ahb_state="$build_dir/ahb-state.bin" "$build_dir/ahb-state.elf"
if (( split_reader )); then
  llvm-objcopy --dump-section .reader_code="$build_dir/reader-code.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/reader-code.bin"
fi
if (( with_ahb_code )); then
  llvm-objcopy --dump-section .ahb_code="$build_dir/ahb-experimental-code.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/ahb-experimental-code.bin"
fi
if (( with_cancel_task )); then
  llvm-objcopy --dump-section .cancel_state="$build_dir/cancel-state.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/cancel-state.bin"
fi
if (( with_event_pump )); then
  llvm-objcopy --dump-section .event_code="$build_dir/event-code.bin" \
    --dump-section .events_state="$build_dir/events-state.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/event-code.bin" "$build_dir/events-state.bin"
  llvm-objcopy --dump-section .event_ingress="$build_dir/event-ingress.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/event-ingress.bin"
  llvm-objcopy --dump-section .event_task="$build_dir/event-task.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/event-task.bin"
  llvm-objcopy --dump-section .event_frame="$build_dir/event-frame.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/event-frame.bin"
  llvm-objcopy --dump-section .event_retire="$build_dir/event-retire.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/event-retire.bin"
fi
if (( with_submission )); then
  llvm-objcopy --dump-section .submission_code="$build_dir/submission-code.bin" \
    --dump-section .submission_state="$build_dir/submission-state.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/submission-code.bin" "$build_dir/submission-state.bin"
fi
if (( with_completion_retire_task )); then
  llvm-objcopy --dump-section .completion_retire_task="$build_dir/completion-retire-task.bin" \
    --dump-section .completion_retire_entry="$build_dir/completion-retire-entry.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/completion-retire-task.bin" "$build_dir/completion-retire-entry.bin"
fi
if (( with_bound_retire_guard )); then
  llvm-objcopy --dump-section .event_retire_guard="$build_dir/event-retire-guard.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/event-retire-guard.bin"
fi
if (( with_flush_capture_task )); then
  llvm-objcopy --dump-section .flush_capture_task="$build_dir/flush-capture-task.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/flush-capture-task.bin"
  llvm-objcopy --dump-section .flush_capture_entry="$build_dir/flush-capture-entry.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/flush-capture-entry.bin"
fi
if (( with_flush_capture )); then
  llvm-objcopy --dump-section .flush_capture="$build_dir/flush-capture.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/flush-capture.bin"
fi
if (( with_completion_ack )); then
  llvm-objcopy --dump-section .completion_ack="$build_dir/completion-ack.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/completion-ack.bin"
fi
if (( with_usb_gap_flush )); then
  flush_binary=usb-gap-flush.bin
  if (( with_spifi_flush || with_metadata_flush_spifi )); then flush_binary=spifi-flush.bin; fi
  llvm-objcopy --dump-section .usb_gap_flush="$build_dir/$flush_binary" \
    --dump-section .flush_state="$build_dir/usb-gap-flush-state.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/$flush_binary" "$build_dir/usb-gap-flush-state.bin"
  llvm-objcopy --dump-section .flush_begin="$build_dir/flush-begin.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/flush-begin.bin"
  llvm-objcopy --dump-section .flush_begin_task="$build_dir/flush-begin-task.bin" "$build_dir/ahb-state.elf"
  llvm-objcopy --dump-section .flush_begin_entry="$build_dir/flush-begin-entry.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/flush-begin-task.bin"
fi
if (( with_completion )); then
  llvm-objcopy --dump-section .completion_code="$build_dir/completion-code.bin" \
    --dump-section .completion_state="$build_dir/completion-state.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/completion-code.bin" "$build_dir/completion-state.bin"
  llvm-objcopy --dump-section .completion_ingress="$build_dir/completion-ingress.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/completion-ingress.bin"
  llvm-objcopy --dump-section .event_router="$build_dir/event-router.bin" "$build_dir/ahb-state.elf"
  sha256sum "$build_dir/event-router.bin"
fi
if (( with_admission )); then
  for section in fixed_patch streamed_patch notification_patch; do
    llvm-objcopy --dump-section ".$section=$build_dir/$section.bin" "$build_dir/ahb-state.elf"
  done
fi
llvm-objdump -d "$build_dir/ahb-state.elf" > "$build_dir/ahb-disassembly.txt"
if (( with_id_hook )); then
  llvm-objcopy --dump-section .id_patch="$build_dir/id_patch.bin" "$build_dir/ahb-state.elf"
fi
if (( with_reply_hook )); then
  llvm-objcopy --dump-section .reply_patch="$build_dir/reply_patch.bin" "$build_dir/ahb-state.elf"
  if [[ "${TT_REPLY_COUNT_GUARD:-0}" == 1 ]]; then
    llvm-objcopy --dump-section .reply_count_patch="$build_dir/reply_count_patch.bin" "$build_dir/ahb-state.elf"
  fi
  llvm-objcopy --dump-section .close_patch="$build_dir/close_patch.bin" "$build_dir/ahb-state.elf"
  llvm-objcopy --dump-section .model_patch="$build_dir/model_patch.bin" "$build_dir/ahb-state.elf"
fi
llvm-readelf -S -s -r "$build_dir/ahb-state.elf" > "$build_dir/ahb-layout.txt"
if (( with_root_lifetime )); then
  llvm-objcopy --dump-section .root_init_patch="$build_dir/root_init_patch.bin" "$build_dir/ahb-state.elf"
  llvm-objcopy --dump-section .service_policy_patch="$build_dir/service_policy_patch.bin" "$build_dir/ahb-state.elf"
fi
if (( with_session_core )); then
  llvm-objcopy --dump-section .usb_reset_patch="$build_dir/usb_reset_patch.bin" "$build_dir/ahb-state.elf"
fi
if (( with_setup_observer )); then
  llvm-objcopy --dump-section .setup_patch="$build_dir/setup_patch.bin" "$build_dir/ahb-state.elf"
  llvm-objcopy --dump-section .setup_copy_patch="$build_dir/setup_copy_patch.bin" "$build_dir/ahb-state.elf"
fi
sha256sum "$build_dir/ahb-hook.bin" "$build_dir/ahb-code.bin" "$build_dir/ahb-state.bin"
echo "Offline state probe: $build_dir"
