#include "phase8-control-core.h"

uint32_t tt_bounded_boolean_pulse(volatile uint8_t *shadow, uint32_t property,
    uint32_t requested, uint32_t ticks, tt_property_write_fn write_property,
    tt_delay_fn delay, struct tt_pulse_result *result) {
    if (!shadow || !write_property || !delay || !result || requested > 1 ||
        ticks == 0 || ticks > 1024) return 3;
    uint32_t original=*shadow;
    if (original > 1) return 4;
    result->original=original; result->requested=requested;
    /* Match the stock front-panel path: update its local shadow first, then
       forward the same value through the service wrapper. */
    *shadow=(uint8_t)requested;
    result->set_status=write_property(1,property,requested);
    result->set_shadow=*shadow;
    if (result->set_status >= 0 && result->set_shadow == requested) delay(ticks);
    *shadow=(uint8_t)original;
    result->restore_status=write_property(1,property,original);
    result->restored_shadow=*shadow;
    if (result->restore_status < 0 || result->restored_shadow != original) return 5;
    if (result->set_status < 0 || result->set_shadow != requested) return 6;
    return 0;
}

uint32_t tt_bounded_boolean_group_disable(volatile uint8_t *shadows,
    const uint32_t *properties, uint32_t count, uint32_t ticks,
    tt_property_write_fn write_property, tt_delay_fn delay,
    struct tt_boolean_group_result *result) {
    if (!shadows || !properties || !write_property || !delay || !result ||
        count == 0 || count > 5 || ticks == 0 || ticks > 1024) return 3;
    result->original_mask=0; result->set_verified_mask=0;
    result->restore_verified_mask=0; result->first_set_error=0;
    result->first_restore_error=0;
    uint32_t journal[5];
    for (uint32_t i=0;i<count;++i) {
        journal[i]=shadows[i];
        if (journal[i]>1) return 4;
        result->original_mask|=journal[i]<<i;
    }
    uint32_t changed=0;
    for (uint32_t i=0;i<count;++i) {
        shadows[i]=0;
        int32_t status=write_property(1,properties[i],0);
        if (status<0) {
            result->first_set_error=status;
            break;
        }
        if (shadows[i]!=0) {
            result->first_set_error=-1;
            break;
        }
        result->set_verified_mask|=1u<<i;
        changed=i+1;
    }
    if (result->first_set_error==0 &&
        result->set_verified_mask==((1u<<count)-1u)) delay(ticks);
    /* Restore every touched field in reverse order, including the field whose
       forward call failed after its shadow was stored. */
    if (changed<count && shadows[changed]==0) ++changed;
    while (changed) {
        uint32_t i=--changed;
        shadows[i]=(uint8_t)journal[i];
        int32_t status=write_property(1,properties[i],journal[i]);
        if (status<0 && result->first_restore_error==0)
            result->first_restore_error=status;
        if (status>=0 && shadows[i]==journal[i])
            result->restore_verified_mask|=1u<<i;
    }
    for (uint32_t i=0;i<count;++i)
        if (shadows[i]==journal[i]) result->restore_verified_mask|=1u<<i;
    if (result->first_restore_error<0 ||
        result->restore_verified_mask!=((1u<<count)-1u)) return 5;
    if (result->first_set_error<0 ||
        result->set_verified_mask!=((1u<<count)-1u)) return 6;
    return 0;
}
