#include "phase10-control-core.h"

static uint32_t restore_internal(struct tt_scalar_journal *journal,
    uint32_t selector, uint32_t maximum, uint32_t delay_ticks,
    tt_scalar_read_fn read_value, tt_scalar_write_fn write_value,
    tt_control_delay_fn delay) {
    uint32_t observed = maximum + 1u;
    journal->restore_status = write_value(selector, journal->original);
    if (journal->restore_status < 0)
        return TT_CONTROL_COMPENSATION_FAILED;
    delay(delay_ticks);
    journal->restore_status = read_value(selector, &observed);
    if (journal->restore_status < 0 || observed != journal->original)
        return TT_CONTROL_COMPENSATION_FAILED;
    journal->applied = observed;
    journal->valid = 0;
    return TT_CONTROL_OK;
}

uint32_t tt_scalar_set_journaled(struct tt_scalar_journal *journal,
    uint32_t selector, uint32_t target, uint32_t maximum, uint32_t delay_ticks,
    tt_scalar_read_fn read_value, tt_scalar_write_fn write_value,
    tt_control_delay_fn delay) {
    uint32_t observed = maximum + 1u;
    if (!journal || !read_value || !write_value || !delay || target > maximum)
        return TT_CONTROL_INVALID;
    if (!journal->valid) {
        journal->set_status = read_value(selector, &observed);
        if (journal->set_status < 0 || observed > maximum)
            return TT_CONTROL_READ_FAILED;
        journal->original = observed;
        journal->applied = observed;
        journal->valid = 1;
    }
    journal->set_status = write_value(selector, target);
    if (journal->set_status < 0) {
        uint32_t restored = restore_internal(journal, selector, maximum,
            delay_ticks, read_value, write_value, delay);
        return restored == TT_CONTROL_OK ? TT_CONTROL_WRITE_FAILED : restored;
    }
    delay(delay_ticks);
    journal->set_status = read_value(selector, &observed);
    if (journal->set_status < 0 || observed != target) {
        uint32_t restored = restore_internal(journal, selector, maximum,
            delay_ticks, read_value, write_value, delay);
        return restored == TT_CONTROL_OK ? TT_CONTROL_READBACK_FAILED : restored;
    }
    journal->applied = observed;
    return TT_CONTROL_OK;
}

uint32_t tt_scalar_restore(struct tt_scalar_journal *journal,
    uint32_t selector, uint32_t maximum, uint32_t delay_ticks,
    tt_scalar_read_fn read_value, tt_scalar_write_fn write_value,
    tt_control_delay_fn delay) {
    if (!journal || !read_value || !write_value || !delay)
        return TT_CONTROL_INVALID;
    if (!journal->valid)
        return TT_CONTROL_OK;
    if (journal->original > maximum)
        return TT_CONTROL_INVALID;
    return restore_internal(journal, selector, maximum, delay_ticks,
        read_value, write_value, delay);
}
