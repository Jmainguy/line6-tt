#include <assert.h>
#include <string.h>
#include "tt-reader-events.h"
_Static_assert(sizeof(struct tt_reader_events)==124,"event state cost");
int main(void) {
    /* Replacement/reset generations and arrivals before/after retirement:
     * only the exact detached record may be cleared, never queued work. */
    for(unsigned pending=0;pending<=8;++pending) {
        struct tt_reader_events q={0};
        struct tt_reader_event record;
        assert(tt_events_push(&q,7,2));
        assert(tt_events_claim(&q,&record)==TT_EVENT_TAKEN);
        struct tt_reader_event old=record;
        for(unsigned i=0;i<pending;++i) assert(tt_events_push(&q,8,3));
        struct tt_reader_events before=q;
        for(unsigned field=0;field<3;++field) {
            struct tt_reader_event wrong=record;
            if(field==0) ++wrong.serial;
            if(field==1) ++wrong.epoch;
            if(field==2) ++wrong.code;
            struct tt_reader_event saved=wrong;
            assert(!tt_events_retire(&q,&wrong));
            assert(!memcmp(&q,&before,sizeof(q)));
            assert(!memcmp(&wrong,&saved,sizeof(wrong)));
        }
        assert(!tt_events_current(&q,record.serial,8));
        assert(tt_events_retire(&q,&record)); /* stale but still owned */
        assert(!record.serial && !record.epoch && !record.code);
        assert(!q.active.serial && q.count==pending && q.head==before.head);
        assert(q.serial==before.serial && !memcmp(q.queue,before.queue,sizeof(q.queue)));
        assert(!tt_events_retire(&q,&old)); /* duplicate tail */
        if(pending<8) assert(tt_events_push(&q,8,4));
        assert(tt_events_claim(&q,&record)==TT_EVENT_TAKEN);
        before=q;
        assert(!tt_events_retire(&q,&old)); /* cannot retire newer claim */
        assert(!memcmp(&q,&before,sizeof(q)));
        q.failed=1;
        before=q;
        assert(!tt_events_retire(&q,&record));
        assert(!memcmp(&q,&before,sizeof(q)));
        assert(!tt_events_retire(0,&record) && !tt_events_retire(&q,0));
    }
    struct tt_reader_events s={0};
    struct tt_reader_event active={0},out={0};
    assert(tt_events_claim(&s,&out)==TT_EVENT_EMPTY);
    for (uint32_t round=0;round<100;++round) {
        assert(tt_events_push(&s,7,1));
        assert(tt_events_claim(&s,&active)==TT_EVENT_TAKEN);
        assert(tt_events_current(&s,active.serial,7));
        for (uint32_t i=0;i<8;++i) assert(tt_events_push(&s,7,2+i%2));
        assert(tt_events_claim(&s,&out)==TT_EVENT_BUSY);
        assert(!tt_events_finish(&s,active.serial+1));
        assert(tt_events_finish(&s,active.serial));
        for (uint32_t i=0;i<8;++i) {
            assert(tt_events_claim(&s,&out)==TT_EVENT_TAKEN);
            assert(out.code==2+i%2 && out.serial==active.serial+i+1);
            assert(!tt_events_finish(&s,active.serial)); /* stale task tail */
            assert(tt_events_current(&s,out.serial,7));
            assert(tt_events_finish(&s,out.serial));
        }
        assert(tt_events_claim(&s,&out)==TT_EVENT_EMPTY);
    }
    s=(struct tt_reader_events){0};
    assert(tt_events_push(&s,7,1));
    assert(tt_events_claim(&s,&active)==TT_EVENT_TAKEN);
    assert(tt_events_push(&s,8,1)); /* replacement SETUP during active work */
    assert(!tt_events_current(&s,active.serial,8));
    assert(tt_events_finish(&s,active.serial));
    assert(tt_events_claim(&s,&out)==TT_EVENT_TAKEN && out.epoch==8);
    assert(!tt_events_finish(&s,active.serial));
    for (unsigned i=0;i<8;++i) assert(tt_events_push(&s,8,2));
    struct tt_reader_events before=s;
    assert(!tt_events_push(&s,8,3) && s.failed);
    assert(!memcmp(before.queue,s.queue,sizeof(s.queue)));
    assert(!memcmp(&before.active,&s.active,sizeof(s.active)));
    assert(tt_events_claim(&s,&out)==TT_EVENT_FAILED);
    assert(!tt_events_current(&s,s.active.serial,8));
    assert(!tt_events_finish(&s,s.active.serial));
    for (uint32_t code=0;code<10;++code) {
        s=(struct tt_reader_events){0};
        assert(tt_events_push(&s,1,code)==(code>=1 && code<=7));
    }
    s=(struct tt_reader_events){.serial=UINT32_MAX-2};
    assert(tt_events_push(&s,1,1) && s.serial==UINT32_MAX-1);
    assert(!tt_events_push(&s,1,1) && s.failed);
    s=(struct tt_reader_events){0}; assert(!tt_events_push(&s,0,1));
    s=(struct tt_reader_events){0}; assert(!tt_events_push(&s,UINT32_MAX,1));
    s=(struct tt_reader_events){.head=8}; assert(!tt_events_push(&s,1,1));
    s=(struct tt_reader_events){.count=9}; assert(tt_events_claim(&s,&out)==TT_EVENT_FAILED);
    assert(tt_events_claim(0,&out)==TT_EVENT_FAILED);
    assert(tt_events_claim(&s,0)==TT_EVENT_FAILED);
    assert(!tt_events_finish(0,1) && !tt_events_current(0,1,1));
    return 0;
}
