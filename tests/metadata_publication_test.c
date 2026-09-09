#include <assert.h>
#include "tt-metadata-publication.h"

static struct tt_setup_capture capture(uint32_t generation) {
    return (struct tt_setup_capture){generation, 0x002a69c0u, 20u << 16};
}
static int take(struct tt_metadata_publication *p, struct tt_setup_capture *c,
        struct tt_setup_epoch *e, unsigned pending) {
    return tt_metadata_publication_take(p,c,e,pending,TT_USB_CONTEXT,0x80,
                                       TT_USB_EP0_IN_BUFFER,20);
}
int main(void) {
    _Static_assert(sizeof(struct tt_metadata_publication)==8,"publication ABI");
    struct tt_metadata_publication p={0};
    struct tt_setup_epoch e={2};
    struct tt_setup_capture c=capture(2);
    assert(!take(&p,&c,&e,0));
    assert(tt_metadata_publication_commit(&p,&c,&e,0,2,1));
    assert(take(&p,&c,&e,0));
    assert(!take(&p,&c,&e,0));
    assert(!tt_metadata_publication_commit(&p,&c,&e,0,2,1));
    assert(p.generation==2 && !p.armed);
    /* Revocation precedes buffer reuse and does not erase replay history. */
    e.current=3; c=capture(3);
    assert(tt_metadata_publication_commit(&p,&c,&e,0,3,1));
    tt_metadata_publication_begin(&p);
    assert(!take(&p,&c,&e,0) && p.generation==3);
    for (unsigned fault=0; fault<12; ++fault) {
        p=(struct tt_metadata_publication){0}; e.current=7; c=capture(7);
        assert(tt_metadata_publication_commit(&p,&c,&e,0,7,1));
        unsigned pending=0;
        uintptr_t context=TT_USB_CONTEXT, data=TT_USB_EP0_IN_BUFFER;
        uint32_t endpoint=0x80,length=20;
        switch(fault) {
        case 0: pending=1; break;
        case 1: e.current=8; break;
        case 2: e.current=UINT32_MAX; break;
        case 3: c.generation=8; break;
        case 4: c.setup0^=1; break;
        case 5: c.setup1^=1; break;
        case 6: context++; break;
        case 7: endpoint=0; break;
        case 8: data++; break;
        case 9: length=19; break;
        case 10: p.armed=2; break;
        case 11: e.current=1; break;
        }
        assert(!tt_metadata_publication_take(&p,&c,&e,pending,context,endpoint,data,length));
        assert(!p.armed && p.generation==7);
        e.current=7; c=capture(7);
        assert(!take(&p,&c,&e,0)); /* clearing transient fault cannot reuse */
        assert(!tt_metadata_publication_commit(&p,&c,&e,0,7,1));
        e.current=8; c=capture(8);
        assert(tt_metadata_publication_commit(&p,&c,&e,0,8,1));
        assert(take(&p,&c,&e,0));
    }
    for (uint32_t generation=0;generation<256;generation++) {
        p=(struct tt_metadata_publication){0}; e.current=generation; c=capture(generation);
        int valid=generation>TT_SETUP_BOOT_EPOCH;
        assert(tt_metadata_publication_commit(&p,&c,&e,0,generation,1)==valid);
        assert(take(&p,&c,&e,0)==valid);
    }
    /* Capture made before a new SETUP must not be relabeled with the new ID. */
    p=(struct tt_metadata_publication){0}; e.current=9; c=capture(9);
    assert(!tt_metadata_publication_commit(&p,&c,&e,0,8,1));
    for (unsigned bit=0;bit<32;bit++) {
        p=(struct tt_metadata_publication){0}; e.current=9; c=capture(9);
        c.setup0 ^= 1u<<bit;
        assert(!tt_metadata_publication_commit(&p,&c,&e,0,9,1));
        c=capture(9); c.setup1 ^= 1u<<bit;
        assert(!tt_metadata_publication_commit(&p,&c,&e,0,9,1));
    }
    const int results[]={-1,0,2,0x7fffffff};
    for(unsigned i=0;i<sizeof(results)/sizeof(results[0]);i++) {
        p=(struct tt_metadata_publication){8,1};e.current=9;c=capture(9);
        assert(!tt_metadata_publication_commit(&p,&c,&e,0,9,results[i]));
        assert(!p.armed && p.generation==8);
    }
    p=(struct tt_metadata_publication){0}; e.current=UINT32_MAX-1;c=capture(e.current);
    assert(tt_metadata_publication_commit(&p,&c,&e,0,e.current,1));
    assert(take(&p,&c,&e,0));
    tt_setup_close(&e);c=capture(e.current);
    assert(!tt_metadata_publication_commit(&p,&c,&e,0,e.current,1));
    e.current=2;c=capture(2); /* invalid lifetime reset cannot roll back history */
    assert(!tt_metadata_publication_commit(&p,&c,&e,0,2,1));
    assert(!tt_metadata_publication_commit(0,&c,&e,0,2,1));
    assert(!tt_metadata_publication_commit(&p,0,&e,0,2,1));
    assert(!tt_metadata_publication_commit(&p,&c,0,0,2,1));
    assert(!take(0,&c,&e,0));
    tt_metadata_publication_begin(0);
    return 0;
}
