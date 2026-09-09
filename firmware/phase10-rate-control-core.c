#include "phase10-rate-control-core.h"

uint8_t tt_rate_bridge_state(uint32_t rate_hz) {
    if (rate_hz == TT_RATE_48K) return 0u;
    if (rate_hz == TT_RATE_96K) return 1u;
    if (rate_hz == TT_RATE_192K) return 3u;
    return 2u; /* Prohibited sentinel: never sent to hardware. */
}

static int rollback(struct tt_rate_control *control,
                    const struct tt_rate_ops *ops,
                    void *context,
                    uint32_t prior_hz,
                    uint8_t prior_bridge) {
    int failed = 0;
    if (!control->codec_reset_asserted) {
        if (!ops->codec_reset(context, 1)) failed = 1;
        else control->codec_reset_asserted = 1u;
    }
    if (!ops->bridge_write_readback(context, prior_bridge)) failed = 1;
    else control->bridge_state = prior_bridge;
    if (!ops->install_rate(context, prior_hz)) failed = 1;
    if (!ops->restart_clocks(context)) failed = 1;
    if (!ops->codec_reset(context, 0)) failed = 1;
    else control->codec_reset_asserted = 0u;
    if (!ops->resume(context)) failed = 1;
    if (!failed) control->current_hz = prior_hz;
    return failed ? TT_RATE_ROLLBACK_FAILED : TT_RATE_OK;
}

int tt_rate_transition(struct tt_rate_control *control,
                       const struct tt_rate_ops *ops,
                       void *context,
                       uint32_t rate_hz) {
    const uint8_t target_bridge = tt_rate_bridge_state(rate_hz);
    uint32_t prior_hz;
    uint8_t prior_bridge;
    int error = TT_RATE_OK;

    if (!control || !ops || !ops->quiesce || !ops->codec_reset ||
        !ops->bridge_write_readback || !ops->install_rate ||
        !ops->restart_clocks || !ops->resume || target_bridge == 2u)
        return TT_RATE_INVALID;
    if (control->busy) return TT_RATE_BUSY;
    if (control->current_hz == rate_hz) return TT_RATE_OK;

    prior_hz = control->current_hz;
    prior_bridge = control->bridge_state;
    control->busy = 1u;
    control->requested_hz = rate_hz;
    control->epoch++;
    control->primary_error = 0u;
    control->rollback_error = 0u;

    if (!ops->quiesce(context)) error = TT_RATE_QUIESCE_FAILED;
    else if (!ops->codec_reset(context, 1)) error = TT_RATE_RESET_FAILED;
    else {
        control->codec_reset_asserted = 1u;
        if (!ops->bridge_write_readback(context, target_bridge)) error = TT_RATE_BRIDGE_FAILED;
        else {
            control->bridge_state = target_bridge;
            if (!ops->install_rate(context, rate_hz)) error = TT_RATE_CLOCK_FAILED;
            else if (!ops->restart_clocks(context)) error = TT_RATE_RESTART_FAILED;
            else if (!ops->codec_reset(context, 0)) error = TT_RATE_RELEASE_FAILED;
            else {
                control->codec_reset_asserted = 0u;
                if (!ops->resume(context)) error = TT_RATE_RESUME_FAILED;
            }
        }
    }

    if (error == TT_RATE_OK) {
        control->current_hz = rate_hz;
        control->completed_epoch = control->epoch;
    } else {
        control->primary_error = (uint32_t)error;
        if (error == TT_RATE_QUIESCE_FAILED) {
            /* No reset, bridge, or clock mutation has occurred. */
            control->rollback_error = ops->resume(context) ? 0u : TT_RATE_ROLLBACK_FAILED;
        } else {
            control->rollback_error = (uint32_t)rollback(
                control, ops, context, prior_hz, prior_bridge);
        }
    }
    control->busy = 0u;
    return control->rollback_error ? TT_RATE_ROLLBACK_FAILED : error;
}
