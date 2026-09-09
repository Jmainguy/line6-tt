/* EXPERIMENTAL offline fit only: AHB execute/ownership/loader gates OPEN. */
ENTRY(phase3_hook)
stock_request_1_resume = 0x1000b980;
stock_epilogue = 0x1000b9a8;
tt_metadata_stock_epilogue = stock_epilogue + 1;
tt_stock_fixed_resume = 0x100824d0;
tt_stock_streamed_resume = 0x100824fe;
tt_stock_notification_resume = 0x1008257e;
tt_stock_id_step_resume = 0x10082292;
tt_stock_reply_resume = 0x10082fec;
tt_reply_count_resume = 0x1008269c;
tt_stock_reply_done = 0x1008301c;
tt_stock_close_resume = 0x100829da;
tt_stock_model_resume = 0x10082bd8;
tt_stock_root_resume = 0x100832de;
tt_stock_service_init = 0x100884bd;
tt_stock_reader_kick = 0x1000a1e9;
tt_stock_usb_reset = 0x10011915;
tt_stock_setup_resume = 0x100120a1;
tt_stock_setup_copy = 0x10011ee5;
tt_stock_cancel_sleep = 0x100168ad;
tt_stock_event_signal = 0x100165cf;
tt_stock_event_wait = 0x1001657b;
tt_stock_usb_task = 0x10012801;
/* Offline lifecycle stubs: these must never be packaged as live bindings. */
tt_metadata_stock_phase3_return = 0x10012f23;
tt_metadata_cancel_terminal = 0x10001021;
PROVIDE(tt_status_attribution_provider = 0x10001061);
PROVIDE(tt_metadata_publication_state = tt_metadata_publication);
tt_status_stock_resume = 0x10012105;
/* Task loop lifecycle destinations remain explicit offline placeholders. */
tt_reader_task_fault = 0x10001061;
PROVIDE(tt_reader_task_stale = 0x10001081);
SECTIONS {
    .hook 0x1000b97c : { KEEP(*(.hook)) }
    .usb_reset_patch 0x100125b6 : { KEEP(*(.usb_reset_patch)) }
    .setup_patch 0x1001209c : { KEEP(*(.setup_patch)) }
    .setup_copy_patch 0x1001283a : { KEEP(*(.setup_copy_patch)) }
    .payload 0x1001731c : {
        KEEP(*(.payload))
        KEEP(*(.payload.monitor))
        KEEP(*(.payload.bridge))
        KEEP(*(EXCLUDE_FILE (*meta_lifecycle_*.o *lifecycle.o *reply.o *reply_hook.o *reader_close_hook.o *reader_model_hook.o *frame_hook_*.o *frame_helpers.o *frame_ring.o *read_policy.o *request_id_hook.o *reader_wire.o *reader_dispatch.o *reader_cancel.o *reader_setup.o *reader_cancel_task.o *reader_cancel_task_entry.o *event_pump.o *event_pump_entry.o *submission.o *completion.o *usb_gap_flush.o *usb_gap_flush_entry.o *metadata_observer.o *metadata_transmit.o *metadata_task_start.o *metadata_transmit_io.o) .text* .rodata*))
        KEEP(*(.setup_hook))
        KEEP(*(.root_lifetime_near))
        KEEP(*(.root_policy_activation))
        KEEP(*(.reply_count_guard))
    }
    .id_patch 0x10082288 : { KEEP(*(.id_patch)) }
    .metadata_commit 0x10017f24 : AT(0x10017f24) { KEEP(*(.metadata_commit)) }
    ASSERT(SIZEOF(.metadata_commit) == 0 || ADDR(.payload) + SIZEOF(.payload) <= 0x10017f24,
        "near payload overlaps metadata commit")
    ASSERT(ADDR(.metadata_commit) + SIZEOF(.metadata_commit) <= 0x10018000,
        "metadata commit exceeds near bank")
    .metadata_descriptor 0x10017f90 : AT(0x10017f90) { KEEP(*(.metadata_descriptor)) }
    ASSERT(SIZEOF(.metadata_descriptor) == 0 ||
        ADDR(.metadata_commit) + SIZEOF(.metadata_commit) <= 0x10017f90,
        "metadata commit overlaps descriptor builder")
    ASSERT(SIZEOF(.metadata_descriptor) == 0 || DEFINED(TT_METADATA_PUBLICATION),
        "metadata descriptor requires publication layout")
    ASSERT(ADDR(.metadata_descriptor) + SIZEOF(.metadata_descriptor) <= 0x10018000,
        "metadata descriptor exceeds near bank")
    .metadata_observer_state 0x10017fd0 : AT(0x10017fd0) { KEEP(*(.metadata_observer_state)) }
    ASSERT(SIZEOF(.metadata_observer_state) == 0 ||
        ADDR(.metadata_descriptor) + SIZEOF(.metadata_descriptor) <= 0x10017fd0,
        "descriptor overlaps observer state")
    ASSERT(SIZEOF(.metadata_observer_state) == 0 || SIZEOF(.metadata_observer_state) == 24,
        "observer state ABI mismatch")
    ASSERT(ADDR(.metadata_observer_state) + SIZEOF(.metadata_observer_state) <= 0x10018000,
        "observer state exceeds near bank")
    ASSERT(SIZEOF(.metadata_observer) == 0 ||
        (DEFINED(TT_METADATA_PUBLICATION) && !DEFINED(TT_SPIFI_FLUSH)),
        "observer requires publication layout and exclusive SPIFI tail")
    ASSERT(ADDR(.metadata_observer) + SIZEOF(.metadata_observer) <= 0x14030000,
        "observer exceeds SPIFI tail")
    .fixed_patch 0x100824cc : { KEEP(*(.fixed_patch)) }
    .streamed_patch 0x100824fa : { KEEP(*(.streamed_patch)) }
    .notification_patch 0x1008257a : { KEEP(*(.notification_patch)) }
    .reply_patch 0x10082fe8 : { KEEP(*(.reply_patch)) }
    .reply_count_patch 0x10082698 : { KEEP(*(.reply_count_patch)) }
    ASSERT(SIZEOF(.reply_count_patch) == 0 || SIZEOF(.reply_count_patch) == 4,
        "count guard must replace exactly shift/store")
    .close_patch 0x100829d6 : { KEEP(*(.close_patch)) }
    .model_patch 0x10082bd4 : { KEEP(*(.model_patch)) }
    .root_init_patch 0x100832da : { KEEP(*(.root_init_patch)) }
    .service_policy_patch 0x10086a82 : { KEEP(*(.service_policy_patch)) }
    ASSERT(SIZEOF(.service_policy_patch) == 0 || SIZEOF(.service_policy_patch) == 4,
        "service policy patch must replace exactly one stock BL")
    .reader_code 0x10089930 : {
        KEEP(*lifecycle.o(.text* .rodata*))
        KEEP(*reply.o(.text* .rodata*))
        KEEP(*frame_hook_*.o(.text* .rodata*))
        KEEP(*frame_helpers.o(.text* .rodata*))
        KEEP(*frame_ring.o(.text* .rodata*))
        KEEP(*request_id_hook.o(.text* .rodata*))
        KEEP(*reply_hook.o(.text* .rodata*))
        KEEP(*reader_close_hook.o(.text* .rodata*))
        KEEP(*reader_model_hook.o(.text* .rodata*))
        KEEP(*(.root_lifetime_code))
    }
    .completion_code ALIGN(4) : { KEEP(*completion.o(.text* .rodata*)) }
    .metadata_adapter 0x10089ef0 : { KEEP(*(.metadata_adapter)) }
    ASSERT(SIZEOF(.metadata_adapter) == 0 || DEFINED(TT_METADATA_AHB),
        "metadata adapter requires RAM snapshot variant")
    ASSERT(ADDR(.completion_code) + SIZEOF(.completion_code) <= 0x10089ef0,
        "completion code overlaps metadata candidate gap")
    ASSERT(ADDR(.metadata_adapter) + SIZEOF(.metadata_adapter) <= 0x1008a000,
        "metadata adapter exceeds second-local candidate gap")
    .metadata_entry 0x10089f78 : { KEEP(*(.metadata_entry)) }
    ASSERT(SIZEOF(.metadata_entry) == 0 || SIZEOF(.metadata_adapter) != 0,
        "metadata entry requires adapter")
    ASSERT(SIZEOF(.metadata_entry) == 0 ||
        ADDR(.metadata_adapter) + SIZEOF(.metadata_adapter) <= 0x10089f78,
        "metadata adapter overlaps aligned entry")
    ASSERT(ADDR(.metadata_entry) + SIZEOF(.metadata_entry) <= 0x1008a000,
        "metadata entry exceeds second-local candidate gap")
    .metadata_claim_branch 0x10089fb0 : { KEEP(*(.metadata_claim_branch)) }
    ASSERT(SIZEOF(.metadata_claim_branch) == 0 || SIZEOF(.metadata_result) != 0,
        "metadata branch requires result wrapper")
    ASSERT(SIZEOF(.metadata_claim_branch) == 0 ||
        ADDR(.metadata_entry) + SIZEOF(.metadata_entry) <= 0x10089fb0,
        "metadata entry overlaps claim branch")
    ASSERT(ADDR(.metadata_claim_branch) + SIZEOF(.metadata_claim_branch) <= 0x1008a000,
        "metadata claim branch exceeds second-local candidate gap")
    .ahb_state 0x200020a4 : {
        KEEP(*(.payload.state))
        . = ALIGN(4);
        /* Optional installed-diagnostic profile: code follows bridge state,
         * reader state follows code. Loader must initialize this whole span. */
        KEEP(*(.ahb_monitor))
        . = ALIGN(4);
        KEEP(*(.bss*))
        KEEP(*(.frame_state))
        KEEP(*(.policy_state))
        KEEP(*(.prepared_frame))
        KEEP(*(.host_transaction))
        KEEP(*(.reader_session))
        tt_event_epoch = .;
        tt_metadata_epoch = .;
        tt_submission_epoch = .;
        tt_flush_epoch = .;
        KEEP(*(.setup_epoch))
        tt_metadata_capture = .;
        KEEP(*(.setup_capture))
    }
    .ahb_code ALIGN(32) : {
        KEEP(*read_policy.o(.text* .rodata*))
        KEEP(*reader_wire.o(.text* .rodata*))
        KEEP(*reader_dispatch.o(.text* .rodata*))
        KEEP(*reader_cancel.o(.text* .rodata*))
        KEEP(*reader_setup.o(.text* .rodata*))
        KEEP(*(.ahb_adapter))
        KEEP(*reader_cancel_task_entry.o(.text*))
        KEEP(*reader_cancel_task.o(.text* .rodata*))
    }
    .cancel_state ALIGN(4) : { KEEP(*(.cancel_state)) }
    .event_code ALIGN(4) : {
        KEEP(*event_pump_entry.o(.text*))
        KEEP(*event_pump.o(.text* .rodata*))
    }
    .events_state ALIGN(4) : { KEEP(*(.events_state)) }
    .event_ingress ALIGN(4) : {
        KEEP(*(.event_ingress_entry))
        KEEP(*(.event_ingress))
    }
    .event_task ALIGN(4) : {
        KEEP(*(.event_task_entry))
        KEEP(*(.event_task))
    }
    .event_frame ALIGN(4) : { KEEP(*(.event_frame)) }
    .event_retire ALIGN(4) : {
        KEEP(*(.event_retire_entry))
        KEEP(*(.event_retire))
    }
    .submission_code ALIGN(4) : { KEEP(*submission.o(.text* .rodata*)) }
    .submission_state ALIGN(4) : { KEEP(*(.submission_state)) }
    .completion_state ALIGN(4) : { KEEP(*(.completion_state)) }
    .completion_ingress ALIGN(4) : {
        KEEP(*(.completion_ingress_entry))
        KEEP(*(.completion_ingress))
    }
    .event_router ALIGN(4) : { KEEP(*(.event_router)) }
    .flush_begin (DEFINED(TT_RETAINED_LIFECYCLE) ? ALIGN(ADDR(.payload)+SIZEOF(.payload),4) : ALIGN(4)) :
        AT(DEFINED(TT_RETAINED_LIFECYCLE) ? ALIGN(ADDR(.payload)+SIZEOF(.payload),4) : ADDR(.flush_begin)) { KEEP(*(.flush_begin)) }
    .flush_begin_task (DEFINED(TT_RETAINED_LIFECYCLE) ? 0x1402f144 : ALIGN(4)) :
        AT(DEFINED(TT_RETAINED_LIFECYCLE) ? 0x1402f144 : ADDR(.flush_begin_task)) { KEEP(*(.flush_begin_task)) }
    ASSERT(!DEFINED(TT_RETAINED_LIFECYCLE) ||
        (ADDR(.flush_begin)+SIZEOF(.flush_begin)<=ADDR(.metadata_commit) &&
         ADDR(.status_route)+SIZEOF(.status_route)<=ADDR(.flush_begin_task) &&
         ADDR(.flush_begin_task)+SIZEOF(.flush_begin_task)<=0x1402f200),
        "retained flush helpers exceed their gaps")
    .flush_begin_entry (DEFINED(TT_RETAINED_LIFECYCLE) ? ALIGN(ADDR(.event_router)+SIZEOF(.event_router),4) : ALIGN(4)) : { KEEP(*(.flush_begin_entry)) }
    /* Experimental placement only; no loader or runtime ownership approval. */
    .flash_metadata (DEFINED(TT_RETAINED_LIFECYCLE) ? 0x1402e8e8 : (DEFINED(TT_METADATA_AHB) ? 0x20003f2c : 0x2000d480)) :
        AT(DEFINED(TT_RETAINED_LIFECYCLE) ? 0x1402e8e8 : (DEFINED(TT_METADATA_AHB) ? 0x20003f2c : 0x2000d480)) { KEEP(*(.flash_metadata)) }
    ASSERT(SIZEOF(.flash_metadata) == 0 || DEFINED(TT_SPIFI_FLUSH) || DEFINED(TT_METADATA_AHB), "metadata requires reserved placement")
    ASSERT(ADDR(.flash_metadata) + SIZEOF(.flash_metadata) <=
        (DEFINED(TT_METADATA_AHB) ? 0x20004000 : 0x2000d694), "metadata exceeds reserved SRAM")
    .metadata_lower_entry (DEFINED(TT_RETAINED_LIFECYCLE) ? 0x1402e954 : 0x20003f98) :
        AT(DEFINED(TT_RETAINED_LIFECYCLE) ? 0x1402e954 : 0x20003f98) { KEEP(*(.metadata_lower_entry)) }
    ASSERT(!DEFINED(TT_RETAINED_LIFECYCLE) ||
        (ADDR(.cancel_init)+SIZEOF(.cancel_init)<=ADDR(.flash_metadata) &&
         ADDR(.flash_metadata)+SIZEOF(.flash_metadata)<=ADDR(.metadata_lower_entry) &&
         ADDR(.metadata_lower_entry)+SIZEOF(.metadata_lower_entry)<=0x1402ea00),
        "retained metadata helpers exceed flash gap")
    ASSERT(SIZEOF(.metadata_lower_entry) == 0 || SIZEOF(.metadata_claim_branch) != 0,
        "metadata lower entry requires claim branch")
    ASSERT(SIZEOF(.metadata_lower_entry) == 0 ||
        ADDR(.flash_metadata) + SIZEOF(.flash_metadata) <= 0x20003f98,
        "metadata snapshot overlaps lower entry")
    ASSERT(ADDR(.metadata_lower_entry) + SIZEOF(.metadata_lower_entry) <= 0x20004000,
        "metadata lower entry exceeds AHB candidate gap")
    .metadata_publication 0x20003ff8 : AT(0x20003ff8) { KEEP(*(.metadata_publication)) }
    ASSERT(SIZEOF(.metadata_publication) == 0 ||
        ADDR(.metadata_lower_entry) + SIZEOF(.metadata_lower_entry) <= 0x20003ff8,
        "metadata lower entry overlaps publication")
    ASSERT(SIZEOF(.metadata_publication) == 0 || SIZEOF(.metadata_publication) == 8,
        "metadata publication ABI mismatch")
    ASSERT(SIZEOF(.metadata_publication) == 0 || DEFINED(TT_METADATA_PUBLICATION),
        "metadata publication requires dedicated placement variant")
    .usb_gap_flush (DEFINED(TT_METADATA_FLUSH_SPIFI) ? 0x1402e000 : (DEFINED(TT_SPIFI_FLUSH) ? 0x1402d100 : 0x2000d480)) : AT(DEFINED(TT_METADATA_FLUSH_SPIFI) ? 0x1402e000 : (DEFINED(TT_SPIFI_FLUSH) ? 0x1402d100 : 0x2000d480)) {
        KEEP(*usb_gap_flush_entry.o(.text*))
        KEEP(*usb_gap_flush.o(.text* .rodata*))
    }
    .flush_state ((DEFINED(TT_SPIFI_FLUSH) || DEFINED(TT_METADATA_FLUSH_SPIFI)) ? 0x2000d694 : ALIGN(4)) : { KEEP(*(.flush_state)) }
    .shared_flush 0x1402e180 : AT(0x1402e180) { *meta_lifecycle_shared_flush_policy.o(.text* .rodata*) }
    ASSERT(SIZEOF(.shared_flush)==0 || ADDR(.usb_gap_flush)+SIZEOF(.usb_gap_flush)<=0x1402e180,"flush adapter overlaps shared policy")
    ASSERT(ADDR(.shared_flush)+SIZEOF(.shared_flush)<=0x1402e300,"shared flush overlaps decision")
    .metadata_guard 0x2000d6b8 : { KEEP(*(.metadata_guard)) }
    ASSERT(SIZEOF(.metadata_guard) == 0 || SIZEOF(.metadata_entry) != 0,
        "metadata guard requires aligned entry")
    ASSERT(SIZEOF(.metadata_guard) == 0 ||
        ADDR(.flush_state) + SIZEOF(.flush_state) <= 0x2000d6b8,
        "flush state overlaps metadata guard")
    ASSERT(ADDR(.metadata_guard) + SIZEOF(.metadata_guard) <= 0x2000d800,
        "metadata guard exceeds USB-bank candidate gap")
    .metadata_result (DEFINED(TT_METADATA_PUBLICATION) ? 0x10089fc4 : 0x2000d790) :
        AT(DEFINED(TT_METADATA_PUBLICATION) ? 0x10089fc4 : 0x2000d790) { KEEP(*(.metadata_result)) }
    ASSERT(SIZEOF(.metadata_result) == 0 || SIZEOF(.metadata_guard) != 0,
        "metadata result requires guard")
    ASSERT(DEFINED(TT_METADATA_PUBLICATION) || SIZEOF(.metadata_result) == 0 ||
        ADDR(.metadata_guard) + SIZEOF(.metadata_guard) <= 0x2000d790,
        "metadata guard overlaps result wrapper")
    ASSERT(ADDR(.metadata_result) + SIZEOF(.metadata_result) <=
        (DEFINED(TT_METADATA_PUBLICATION) ? 0x1008a000 : 0x2000d800),
        "metadata result exceeds USB-bank candidate gap")
    ASSERT(!DEFINED(TT_METADATA_PUBLICATION) ||
        ADDR(.metadata_claim_branch) + SIZEOF(.metadata_claim_branch) <= ADDR(.metadata_result),
        "metadata branch overlaps relocated result")
    ASSERT(ADDR(.usb_gap_flush) + SIZEOF(.usb_gap_flush) <=
        (DEFINED(TT_SPIFI_FLUSH) ? 0x14030000 : 0x2000d800), "flush code placement overflow")
    .completion_ack 0x2000d880 : { KEEP(*(.completion_ack)) }
    .flush_capture ALIGN(4) : { KEEP(*(.flush_capture)) }
    .flush_capture_task ALIGN(4) : { KEEP(*(.flush_capture_task)) }
    .flush_capture_entry ALIGN(4) : { KEEP(*(.flush_capture_entry)) }
    .event_retire_guard ALIGN(4) : { KEEP(*(.event_retire_guard)) }
    .completion_retire_task ALIGN(4) : { KEEP(*(.completion_retire_task)) }
    .completion_retire_entry ALIGN(4) : { KEEP(*(.completion_retire_entry)) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
    ASSERT(ADDR(.payload) + SIZEOF(.payload) <= 0x10018000, "near code overflow")
    ASSERT(ADDR(.reader_code) + SIZEOF(.reader_code) <= 0x1008a000, "reader bank overflow")
    ASSERT(ADDR(.completion_code) + SIZEOF(.completion_code) <= 0x1008a000, "completion bank overflow")
    ASSERT(ADDR(.ahb_code) >= ADDR(.ahb_state) + SIZEOF(.ahb_state), "AHB overlap")
    ASSERT(ADDR(.ahb_code) + SIZEOF(.ahb_code) <= 0x20004000, "AHB code overflow")
    ASSERT(ADDR(.cancel_state) + SIZEOF(.cancel_state) <= 0x20004000, "AHB cancellation state overflow")
    ASSERT(ADDR(.events_state) + SIZEOF(.events_state) <= 0x20004000, "AHB events overflow")
    ASSERT(ADDR(.event_ingress) + SIZEOF(.event_ingress) <= 0x20004000, "AHB ingress overflow")
    ASSERT(ADDR(.event_task) + SIZEOF(.event_task) <= 0x20004000, "AHB task adapter overflow")
    ASSERT(ADDR(.event_frame) + SIZEOF(.event_frame) <= 0x20004000, "AHB task frame entry overflow")
    ASSERT(ADDR(.event_retire) + SIZEOF(.event_retire) <= 0x20004000, "AHB event retirement overflow")
    ASSERT(ADDR(.submission_state) + SIZEOF(.submission_state) <= 0x20004000, "AHB submission overflow")
    ASSERT(ADDR(.completion_state) + SIZEOF(.completion_state) <= 0x20004000, "AHB completion state overflow")
    ASSERT(ADDR(.completion_ingress) + SIZEOF(.completion_ingress) <= 0x20004000, "AHB completion ingress overflow")
    ASSERT(ADDR(.event_router) + SIZEOF(.event_router) <= 0x20004000, "AHB router overflow")
    ASSERT(ADDR(.flush_begin) + SIZEOF(.flush_begin) <= 0x20004000, "AHB flush initializer overflow")
    ASSERT(ADDR(.flush_begin_task) + SIZEOF(.flush_begin_task) <= 0x20004000, "AHB flush admission overflow")
    ASSERT(ADDR(.flush_begin_entry) + SIZEOF(.flush_begin_entry) <= 0x20004000, "AHB flush entry overflow")
    ASSERT(ADDR(.flush_state) + SIZEOF(.flush_state) <= 0x2000d800, "USB gap flush overflow")
    ASSERT(ADDR(.completion_ack) + SIZEOF(.completion_ack) <= 0x2000dc00, "USB gap completion capture overflow")
    ASSERT(ADDR(.flush_capture) + SIZEOF(.flush_capture) <= 0x2000dc00, "USB gap flush capture overflow")
    ASSERT(ADDR(.flush_capture_task) + SIZEOF(.flush_capture_task) <= 0x2000dc00, "USB gap capture task overflow")
    ASSERT(ADDR(.flush_capture_entry) + SIZEOF(.flush_capture_entry) <= 0x2000dc00, "USB gap capture entry overflow")
    ASSERT(ADDR(.event_retire_guard) + SIZEOF(.event_retire_guard) <= 0x2000dc00, "USB gap retirement guard overflow")
    ASSERT(ADDR(.completion_retire_entry) + SIZEOF(.completion_retire_entry) <= 0x2000dc00, "USB gap completion retirement overflow")
    .stale_software_guard 0x1402d004 : AT(0x1402d004) { KEEP(*(.stale_software_guard)) }
    ASSERT(ADDR(.stale_software_guard)+SIZEOF(.stale_software_guard)<=0x1402d100,
        "stale guard overlaps metadata observer")
    .task_stale_route 0x1402efb8 : AT(0x1402efb8) { KEEP(*(.task_stale_route)) }
    ASSERT(ADDR(.task_stale_route)+SIZEOF(.task_stale_route)<=0x1402f000,
        "stale route exceeds resolver gap")
    .metadata_observer 0x1402d100 : AT(0x1402d100) {
        KEEP(*(.observer_begin))
        . = ALIGN(4);
        KEEP(*(.observer_step))
        . = ALIGN(4);
        KEEP(*metadata_observer.o(.text* .rodata*))
    }
    .finish_core (DEFINED(TT_PRIVATE_EVENT) ? 0x1402d280 : 0x1402d2cc) : { *meta_lifecycle_metadata_transfer_finish_arm_probe.o(.text.tt_metadata_transfer_finish) }
    ASSERT(SIZEOF(.finish_core)==0 || ADDR(.metadata_observer)+SIZEOF(.metadata_observer)<=ADDR(.finish_core),"observer overlaps finish")
    ASSERT(ADDR(.finish_core)+SIZEOF(.finish_core)<=0x1402d400,"finish overlaps transmitter")
    .metadata_transmit 0x1402d400 : AT(0x1402d400) {
        KEEP(*(.transmit))
        KEEP(*metadata_transmit.o(.text* .rodata*))
    }
    ASSERT(SIZEOF(.metadata_transmit) == 0 || SIZEOF(.metadata_observer) > 0,
        "transmit requires observer variant")
    ASSERT(ADDR(.metadata_observer) + SIZEOF(.metadata_observer) <= 0x1402d400,
        "observer overlaps transmit")
    ASSERT(ADDR(.metadata_transmit) + SIZEOF(.metadata_transmit) <= 0x14030000,
        "transmit exceeds SPIFI tail")
    .out_poll_core 0x1402d8a0 : { *(.out_poll_core) }
    ASSERT(SIZEOF(.out_poll_core)==0 || ADDR(.metadata_transmit)+SIZEOF(.metadata_transmit)<=0x1402d8a0,"transmit overlaps OUT poll")
    ASSERT(SIZEOF(.out_poll_core)<=0x160,"OUT poll overlaps accounting")
    .root_policy_lifecycle_build 0x1402d998 : { KEEP(*(.root_policy_lifecycle_build)) }
    ASSERT(SIZEOF(.root_policy_lifecycle_build)==0 || DEFINED(TT_RETAINED_LIFECYCLE),"split policy requires retained layout")
    ASSERT(ADDR(.root_policy_lifecycle_build)+SIZEOF(.root_policy_lifecycle_build)<=0x1402da00,"policy builder overlaps accounting")
    .metadata_task_account 0x1402da00 : AT(0x1402da00) { KEEP(*(.task_account)) }
    .shared_submission 0x1402db50 : { *meta_lifecycle_shared_validator.o(.text* .rodata*) }
    ASSERT(SIZEOF(.shared_submission)==0 || ADDR(.metadata_task_account)+SIZEOF(.metadata_task_account)<=0x1402db50,"accounting overlaps shared validator")
    ASSERT(ADDR(.shared_submission)+SIZEOF(.shared_submission)<=0x1402dc00,"shared validator overlaps task start")
    ASSERT(SIZEOF(.metadata_task_account) == 0 || SIZEOF(.metadata_transmit) > 0,
        "accounting requires transmit variant")
    ASSERT(ADDR(.metadata_transmit) + SIZEOF(.metadata_transmit) <= 0x1402da00,
        "transmit overlaps accounting")
    ASSERT(ADDR(.metadata_task_account) + SIZEOF(.metadata_task_account) <= 0x14030000,
        "accounting exceeds SPIFI tail")
    .metadata_task_start 0x1402dc00 : AT(0x1402dc00) {
        KEEP(*(.task_start))
        KEEP(*metadata_task_start.o(.text* .rodata*))
    }
    .metadata_io 0x1402dd00 : AT(0x1402dd00) { KEEP(*metadata_transmit_io.o(.text* .rodata*)) }
    ASSERT(SIZEOF(.metadata_task_start) == 0 || SIZEOF(.metadata_task_account) > 0,
        "task start requires accounting")
    ASSERT(ADDR(.metadata_task_account) + SIZEOF(.metadata_task_account) <= 0x1402dc00,
        "accounting overlaps task start")
    ASSERT(ADDR(.metadata_task_start) + SIZEOF(.metadata_task_start) <= 0x1402dd00,
        "task start overlaps IO")
    ASSERT(ADDR(.metadata_io) + SIZEOF(.metadata_io) <= 0x14030000,
        "IO exceeds SPIFI tail")
    .root_policy_lifecycle_descriptor 0x1402de5c : { KEEP(*(.root_policy_lifecycle_descriptor)) }
    ASSERT(SIZEOF(.root_policy_lifecycle_descriptor)==0 || DEFINED(TT_RETAINED_LIFECYCLE),"split descriptor validator requires retained layout")
    ASSERT(ADDR(.root_policy_lifecycle_descriptor)+SIZEOF(.root_policy_lifecycle_descriptor)<=0x1402df00,"descriptor validator overlaps task entry")
    .metadata_task_entry 0x1402df00 : AT(0x1402df00) { KEEP(*(.metadata_task_entry)) }
    .out_attribution 0x1402df28 : { KEEP(*(.out_attribution_entry)) }
    ASSERT(SIZEOF(.out_attribution)==0 || DEFINED(TT_RETAINED_LIFECYCLE),"OUT attribution requires retained layout")
    ASSERT(ADDR(.out_attribution)+SIZEOF(.out_attribution)<=0x1402e000,"OUT attribution overlaps flush")
    .root_policy_lifecycle_validate 0x1402f074 : { KEEP(*(.root_policy_lifecycle_validate)) }
    ASSERT(SIZEOF(.root_policy_lifecycle_validate)==0 || DEFINED(TT_RETAINED_LIFECYCLE),"split validator requires retained layout")
    ASSERT(ADDR(.root_policy_lifecycle_validate)+SIZEOF(.root_policy_lifecycle_validate)<=0x1402f100,"policy validator overlaps status route")
    ASSERT(SIZEOF(.metadata_task_entry) == 0 || SIZEOF(.metadata_io) > 0,
        "aligned entry requires fixed IO variant")
    ASSERT(ADDR(.metadata_io) + SIZEOF(.metadata_io) <= 0x1402df00,
        "IO overlaps aligned entry")
    ASSERT(ADDR(.metadata_task_entry) + SIZEOF(.metadata_task_entry) <= 0x14030000,
        "aligned entry exceeds SPIFI tail")
    ASSERT(!DEFINED(TT_METADATA_FLUSH_SPIFI) ||
        (SIZEOF(.metadata_task_entry) > 0 && !DEFINED(TT_SPIFI_FLUSH)),
        "combined flash flush requires metadata entry and exclusive variant")
    ASSERT(!DEFINED(TT_METADATA_FLUSH_SPIFI) ||
        ADDR(.metadata_task_entry) + SIZEOF(.metadata_task_entry) <= 0x1402e000,
        "metadata entry overlaps relocated flush")
    ASSERT(!DEFINED(TT_METADATA_FLUSH_SPIFI) ||
        ADDR(.usb_gap_flush) + SIZEOF(.usb_gap_flush) <= 0x14030000,
        "combined flash flush exceeds SPIFI tail")
    .completion_patch 0x10012f1c : AT(0x10012f1c) { *(.completion_patch) }
    .completion_veneer 0x10017fe8 : AT(0x10017fe8) { *(.completion_veneer) }
    .status_patch 0x10012100 : AT(0x10012100) { *(.status_patch) }
    .status_veneer 0x10017ff0 : AT(0x10017ff0) { *(.status_veneer) }
    .status_state 0x2000d480 : AT(0x2000d480) { *(.status_state) }
    .takeover_state 0x2000d48c : { *(.takeover_state) }
    .stock_writer_state 0x2000d4cc : { *(.stock_writer_state) }
    .takeover_ack_state 0x2000d4d0 : { *(.takeover_ack_state) }
    .out_owner_state 0x2000d4d4 : { *(.out_owner_state) }
    .out_observer_state 0x2000d4dc : { *(.out_observer_state) }
    .out_status_state 0x2000d4f4 : { *(.out_status_state) }
    ASSERT(SIZEOF(.out_status_state)==0 || (SIZEOF(.out_status_state)==12 && SIZEOF(.out_observer_state)==24),"OUT status requires observer")
    ASSERT(ADDR(.out_status_state)+SIZEOF(.out_status_state)<=0x2000d694,"OUT status overlaps flush state")
    ASSERT(SIZEOF(.out_observer_state)==0 || (SIZEOF(.out_observer_state)==24 && SIZEOF(.out_owner_state)==8),"OUT observer requires owner")
    ASSERT(SIZEOF(.out_owner_state)==0 || (SIZEOF(.out_owner_state)==8 && SIZEOF(.takeover_state)==64),"OUT owner requires takeover")
    ASSERT(SIZEOF(.takeover_ack_state)==0 || (SIZEOF(.takeover_ack_state)==4 && SIZEOF(.takeover_state)==64),
        "takeover ack requires takeover state")
    ASSERT(SIZEOF(.stock_writer_state)==0 || (SIZEOF(.stock_writer_state)==4 && SIZEOF(.takeover_state)==64),
        "stock writer state requires takeover variant")
    ASSERT(SIZEOF(.takeover_state)==0 || (SIZEOF(.takeover_state)==64 && SIZEOF(.status_state)==12),
        "takeover requires reclaimed flush state space")
    ASSERT(ADDR(.takeover_state)+SIZEOF(.takeover_state)<=0x2000d694,"takeover overlaps flush attempt")
    ASSERT(SIZEOF(.status_state)==0 || (DEFINED(TT_METADATA_FLUSH_SPIFI) && SIZEOF(.status_state)==12),
        "status record requires reclaimed SPIFI-flush space")
    .completion_decision 0x1402e300 : AT(0x1402e300) {
        *(.completion_decision) *meta_lifecycle_metadata_completion_arm_probe.o(.text* .rodata*) }
    .finish_checks (DEFINED(TT_SHARED_CONTROLLER) ? 0x1402e4d4 : 0x1402e508) : {
        *(.finish_entry)
        *meta_lifecycle_metadata_transfer_finish_arm_probe.o(.text.tt_metadata_status_success) }
    ASSERT(SIZEOF(.finish_checks)==0 || ADDR(.completion_decision)+SIZEOF(.completion_decision)<=ADDR(.finish_checks),"decision overlaps finish checks")
    ASSERT(ADDR(.finish_checks)+SIZEOF(.finish_checks)<=ADDR(.completion_route),"finish checks overlap completion route")
    .completion_route (DEFINED(TT_PRIVATE_EVENT) ? 0x1402e60c : 0x1402e600) :
        AT(DEFINED(TT_PRIVATE_EVENT) ? 0x1402e60c : 0x1402e600) { *(.completion_route) }
    .cancel_init 0x1402e700 : AT(0x1402e700) {
        *(.cancel_init) *meta_lifecycle_metadata_cancel_init_arm_probe.o(.text* .rodata*) }
    .cancel_init_entry 0x1402ea00 : AT(0x1402ea00) { *(.cancel_init_entry) }
    .out_poll_entry 0x1402ea20 : { *(.out_poll_entry) }
    .cancel_flush_worker 0x1402eb00 : AT(0x1402eb00) { *(.cancel_flush_worker) }
    .cancel_retire (DEFINED(TT_CANCEL_LEASE) ? 0x1402eb40 : 0x1402ec00) :
        AT(DEFINED(TT_CANCEL_LEASE) ? 0x1402eb40 : 0x1402ec00) {
        *meta_lifecycle_metadata_cancel_retire_arm_probe.o(.text* .rodata*) }
    .out_poll_util 0x1402ef10 : { *meta_lifecycle_metadata_out_poll_arm_probe.o(.text* .rodata*) }
    .reset_intercept 0x1402ee60 : AT(0x1402ee60) { *(.reset_intercept) }
    ASSERT(SIZEOF(.reset_intercept)==0 || ADDR(.cancel_retire)+SIZEOF(.cancel_retire)<=0x1402ee60,"cancel retirement overlaps reset hook")
    ASSERT(ADDR(.reset_intercept)+SIZEOF(.reset_intercept)<=0x1402ef10,"reset hook overlaps resolver")
    .finish_resolve 0x1402ef10 : {
        *meta_lifecycle_metadata_transfer_finish_arm_probe.o(.text.tt_completion_resolve .text.tt_submission_valid .text.tt_events_valid) }
    ASSERT(SIZEOF(.finish_resolve)==0 || (SIZEOF(.out_poll_util)==0 && ADDR(.cancel_retire)+SIZEOF(.cancel_retire)<=0x1402ef10),"finish resolver overlaps prior code")
    ASSERT(SIZEOF(.finish_resolve)<=0xf0,"finish resolver overlaps capture")
    .status_capture 0x1402f000 : AT(0x1402f000) {
        *meta_lifecycle_metadata_status_capture_arm_probe.o(.text* .rodata*) }
    .status_route 0x1402f100 : AT(0x1402f100) { *(.status_route) }
    .receive_gate_patch 0x10011f5a : { *(.receive_gate_patch) }
    .transmit_gate_patch 0x10011fda : { *(.transmit_gate_patch) }
    .receive_return_patch 0x10011fa8 : { *(.receive_return_patch) }
    .transmit_return_patch 0x1001201e : { *(.transmit_return_patch) }
    .stock_owner_veneer 0x10017ff8 : { *(.stock_owner_veneer) }
    .stock_owner_gate 0x1402f200 : { *(.stock_owner_gate) }
    .takeover_adapter 0x1402f300 : {
        *(.takeover_entry) *meta_lifecycle_metadata_takeover_arm_probe.o(.text* .rodata*) }
    ASSERT(ADDR(.takeover_adapter)+SIZEOF(.takeover_adapter)<=0x1402f900,"takeover adapter overlaps handoff")
    .shared_controller 0x1402f700 : { *meta_lifecycle_shared_controller.o(.text* .rodata*) }
    ASSERT(SIZEOF(.shared_controller)==0 || ADDR(.takeover_adapter)+SIZEOF(.takeover_adapter)<=0x1402f700,"takeover overlaps shared controller")
    ASSERT(ADDR(.shared_controller)+SIZEOF(.shared_controller)<=0x1402f7ec,"shared controller overlaps finish IO")
    .finish_io 0x1402f7ec : {
        *meta_lifecycle_metadata_transfer_finish_arm_probe.o(.text.tt_metadata_finish_controller_idle .text.tt_events_current .text.tt_metadata_finish_zero .text.read32 .rodata*) }
    ASSERT(SIZEOF(.finish_io)==0 || ADDR(.takeover_adapter)+SIZEOF(.takeover_adapter)<=0x1402f7ec,"takeover overlaps finish IO")
    ASSERT(SIZEOF(.finish_io)<=0x114,"finish IO overlaps handoff")
    .finish_task_terminal 0x1402f870 : AT(0x1402f870) { *(.finish_task_terminal) }
    ASSERT(SIZEOF(.finish_task_terminal)==0 || ADDR(.finish_io)+SIZEOF(.finish_io)<=0x1402f870,"finish IO overlaps terminal")
    ASSERT(ADDR(.finish_task_terminal)+SIZEOF(.finish_task_terminal)<=0x1402f900,"finish terminal overlaps handoff")
    .takeover_handoff 0x1402f900 : {
        *(.takeover_handoff) *meta_lifecycle_metadata_takeover_handoff.o(.text* .rodata*) }
    ASSERT(ADDR(.takeover_handoff)+SIZEOF(.takeover_handoff)<=0x1402fa00,"handoff overlaps status")
    .root_policy_lifecycle_entry 0x1402f94c : { KEEP(*(.root_policy_lifecycle_entry)) }
    ASSERT(SIZEOF(.root_policy_lifecycle_entry)==0 || DEFINED(TT_RETAINED_LIFECYCLE),"split policy entry requires retained layout")
    ASSERT(ADDR(.root_policy_lifecycle_entry)+SIZEOF(.root_policy_lifecycle_entry)<=0x1402fa00,"policy entry overlaps OUT status")
    .out_status_adapter 0x1402fa00 : {
        *(.out_status_entry) *meta_lifecycle_metadata_out_status_arm_probe.o(.text* .rodata*) }
    ASSERT(ADDR(.out_status_adapter)+SIZEOF(.out_status_adapter)<=0x14030000,"OUT status exceeds flash")
    ASSERT(SIZEOF(.out_poll_entry)==0 || ADDR(.cancel_init_entry)+SIZEOF(.cancel_init_entry)<=0x1402ea20,"cancel entry overlaps OUT poll")
    ASSERT(SIZEOF(.out_poll_entry)<=0xe0,"OUT poll entry overlaps worker")
    ASSERT(SIZEOF(.out_poll_util)==0 || ADDR(.cancel_retire)+SIZEOF(.cancel_retire)<=0x1402ef10,"retirement overlaps poll utilities")
    ASSERT(SIZEOF(.out_poll_util)<=0xf0,"poll utilities overlap status capture")
    ASSERT(SIZEOF(.completion_decision)==0 || DEFINED(TT_METADATA_FLUSH_SPIFI),"lifecycle requires SPIFI flush")
    ASSERT(ADDR(.completion_decision)+SIZEOF(.completion_decision)<=0x1402e600,"decision overlap")
    ASSERT(ADDR(.completion_route)+SIZEOF(.completion_route)<=0x1402e700,"route overlap")
    ASSERT(ADDR(.cancel_init)+SIZEOF(.cancel_init)<=0x1402ea00,"init overlap")
    ASSERT(ADDR(.cancel_init_entry)+SIZEOF(.cancel_init_entry)<=0x1402eb00,"init entry overlap")
    ASSERT(ADDR(.cancel_flush_worker)+SIZEOF(.cancel_flush_worker)<=ADDR(.cancel_retire),"worker overlap")
    ASSERT(ADDR(.cancel_retire)+SIZEOF(.cancel_retire)<=0x1402f000,"retire overlap")
    ASSERT(ADDR(.status_capture)+SIZEOF(.status_capture)<=0x1402f100,"capture overlap")
    ASSERT(ADDR(.status_route)+SIZEOF(.status_route)<=0x1402f200,"status route overlaps owner gate")
    ASSERT(ADDR(.stock_owner_gate)+SIZEOF(.stock_owner_gate)<=0x1402f300,"owner gate exceeds slot")
    ASSERT(ADDR(.stock_owner_veneer)+SIZEOF(.stock_owner_veneer)<=0x10018000,"owner veneer exceeds SRAM")
    .in_attribution 0x1402fedc : AT(0x1402fedc) {
        *(.in_attribution) *meta_lifecycle_in_attribution.o(.text* .rodata*) }
    ASSERT(SIZEOF(.in_attribution)==0 ||
        ADDR(.out_status_adapter)+SIZEOF(.out_status_adapter)<=0x1402fedc,
        "OUT status overlaps IN attribution")
    ASSERT(ADDR(.in_attribution)+SIZEOF(.in_attribution)<=0x14030000,
        "IN attribution exceeds flash")
    .task_loop_route 0x10017ebc : AT(0x10017ebc) { *(.task_loop_route) }
    ASSERT(SIZEOF(.task_loop_route)==0 ||
        (DEFINED(TT_RETAINED_LIFECYCLE) &&
         ADDR(.flush_begin)+SIZEOF(.flush_begin)<=ADDR(.task_loop_route) &&
         ADDR(.task_loop_route)+SIZEOF(.task_loop_route)<=ADDR(.metadata_commit)),
        "task loop exceeds retained near-code gap")
    .task_tail_route 0x1402ffbc : AT(0x1402ffbc) { *(.task_tail_route) }
    ASSERT(SIZEOF(.task_tail_route)==0 ||
        (SIZEOF(.task_loop_route)>0 &&
         ADDR(.in_attribution)+SIZEOF(.in_attribution)<=ADDR(.task_tail_route) &&
         ADDR(.task_tail_route)+SIZEOF(.task_tail_route)<=0x14030000),
        "task tail exceeds remaining flash gap")
}
