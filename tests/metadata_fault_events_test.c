#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-fault-events.h"
int main(void){
    for(unsigned head=0;head<8;++head)for(unsigned fault=0;fault<8;++fault){
        struct tt_reader_events events={.active={1,9,3},.serial=5,.head=head,.count=4,.failed=1};
        const struct tt_reader_event queue[]={{2,9,2},{3,10,1},{4,9,7},{5,11,1}};
        for(unsigned i=0;i<4;++i)events.queue[(head+i)&7u]=queue[i];
        struct tt_completion_bindings binding={{2,1}};
        struct tt_fault_event_receipt receipt={0};
        if(fault==1)binding.event_serial[0]=6;
        if(fault==2)events.queue[head].serial=1;
        if(fault==3)events.queue[head].code=8;
        if(fault==4)binding.event_serial[0]=3;
        if(fault==5)receipt.epoch=9;
        if(fault==6)events.failed=0;
        struct tt_reader_events before=events;
        struct tt_completion_bindings oldbinding=binding;
        struct tt_fault_event_receipt oldreceipt=receipt;
        assert(tt_metadata_fault_events(&events,&binding,9,fault==7?0:1,&receipt)==!fault);
        if(fault){
            assert(!memcmp(&events,&before,sizeof events));
            assert(!memcmp(&binding,&oldbinding,sizeof binding));
            assert(!memcmp(&receipt,&oldreceipt,sizeof receipt));continue;
        }
        assert(events.failed==1 && events.serial==5 && events.head==head && events.count==3);
        assert(!events.active.serial && !binding.event_serial[0] && !binding.event_serial[1]);
        assert(receipt.epoch==9 && receipt.removed==2 && receipt.active_serial==1 && receipt.high_water==5);
        for(unsigned i=0;i<3;++i)assert(!memcmp(&events.queue[(head+i)&7u],&queue[i+1],sizeof queue[i]));
        before=events;
        assert(!tt_metadata_fault_events(&events,&binding,9,1,&receipt));
        assert(!memcmp(&events,&before,sizeof events));
    }
}
