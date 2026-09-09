/* Failed-request software reconciliation only. Common guard, fresh completed
 * two-direction flush and pending-bit handling/exclusion are prerequisites.
 * Keep failure flags and DMA owners: this is NOT permission to resume USB.
 */
#ifndef TT_METADATA_FAULT_EVENTS_H
#define TT_METADATA_FAULT_EVENTS_H
#include "tt-reader-completion.h"
struct tt_fault_event_receipt {uint32_t epoch,removed,active_serial,high_water;};
static inline int tt_fault_event_valid(struct tt_reader_event e,uint32_t high) {
    return e.serial && e.serial!=UINT32_MAX && e.serial<=high &&
        e.epoch>=2 && e.epoch!=UINT32_MAX && e.code>=1 && e.code<=7;
}
static inline int tt_metadata_fault_events(struct tt_reader_events *events,
        struct tt_completion_bindings *binding,uint32_t epoch,int independently_drained,
        struct tt_fault_event_receipt *receipt) {
    if(!events || !binding || !receipt || independently_drained!=1 ||
       epoch<2 || epoch==UINT32_MAX || events->failed!=1 ||
       events->head>=TT_EVENT_CAPACITY || events->count>TT_EVENT_CAPACITY ||
       receipt->epoch || receipt->removed || receipt->active_serial || receipt->high_water)
        return 0;
    struct tt_reader_events next=*events;
    struct tt_fault_event_receipt report={.epoch=epoch,.high_water=events->serial};
    uint32_t found[2]={0,0},previous=0,kept=0;
    for(unsigned i=0;i<=events->count;++i) {
        struct tt_reader_event e=i?events->queue[(events->head+i-1)&7u]:events->active;
        if(!i && !e.serial) {if(e.epoch || e.code)return 0;continue;}
        if(!tt_fault_event_valid(e,events->serial) || e.serial<=previous)return 0;
        previous=e.serial;
        int discard=e.epoch==epoch && e.code<=3;
        for(unsigned d=0;d<2;++d)if(binding->event_serial[d]==e.serial) {
            if(!discard || e.code!=2u+d)return 0;
            found[d]=1;
        }
        if(discard) {
            ++report.removed;
            if(!i){report.active_serial=e.serial;next.active=(struct tt_reader_event){0};}
        } else if(i)next.queue[(events->head+kept++)&7u]=e;
    }
    for(unsigned d=0;d<2;++d)if(binding->event_serial[d] && !found[d])return 0;
    /* No fallible operations after commit begins. Retain serials/head and
     * chronological order; unused ring bytes are not live queue records. */
    next.count=kept;
    *events=next;
    binding->event_serial[0]=binding->event_serial[1]=0;
    *receipt=report;
    return 1;
}
#endif
