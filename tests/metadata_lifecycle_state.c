/* Reserved only by the combined SPIFI-flush lifecycle fit variant. */
#include "../firmware/tt-metadata-completion-status.h"
#include "../firmware/tt-metadata-takeover.h"
#include "../firmware/tt-metadata-prime-observer.h"
struct tt_metadata_completion_status tt_metadata_out_status __attribute__((section(".out_status_state")))={0};
struct tt_metadata_prime_observer tt_metadata_out_observer __attribute__((section(".out_observer_state")))={0};
uint32_t tt_stock_ep0_writers __attribute__((section(".stock_writer_state")))=0;
uint32_t tt_takeover_acknowledged __attribute__((section(".takeover_ack_state")))=0;
struct tt_submission_token tt_metadata_out_owner __attribute__((section(".out_owner_state")))={0};
struct tt_metadata_takeover tt_metadata_takeover_state
    __attribute__((section(".takeover_state")))={0};
struct tt_metadata_completion_status tt_metadata_original_status
    __attribute__((section(".status_state")))={0};
