#include <assert.h>
#include <string.h>
#include "tt-read-snapshot.h"
int main(void) {
    struct tt_read_lifecycle s = {0};
    struct tt_read_result out, before;
    memset(&before,0xa5,sizeof before);
    assert(tt_read_prepare(&s,0x80000000u,UINT32_MAX-5,10));
    struct tt_read_lifecycle saved = s;
    uint32_t wrong[] = {0,1,0x7fffffffu,0x80000001u,UINT32_MAX};
    for (unsigned i=0; i<sizeof wrong/sizeof *wrong; ++i) {
        out=before;
        assert(!tt_read_snapshot(&s,100,wrong[i],&out));
        assert(!memcmp(&out,&before,sizeof out) && !memcmp(&s,&saved,sizeof s));
    }
    assert(tt_read_snapshot(&s,3,0x80000000u,&out));
    assert(out.phase==TT_READ_PREPARED && !out.error && !out.value_bits);
    assert(tt_read_snapshot(&s,4,0x80000000u,&out));
    assert(out.phase==TT_READ_EXPIRED);
    for (unsigned phase=0; phase<=TT_READ_DISCONNECTED; ++phase) {
        for (unsigned error=0; error<2; ++error) {
            s=(struct tt_read_lifecycle){.phase=phase,.request_id=0x80000000u,
                .timeout=10,.error=error ? -42 : 0,.value_bits=0x12345678};
            assert(tt_read_snapshot(&s,1,s.request_id,&out));
            assert(out.phase==phase && out.request_id==s.request_id);
            assert(out.error==(phase==TT_READ_COMPLETE ? s.error : 0));
            assert(out.value_bits==(phase==TT_READ_COMPLETE && !error ? s.value_bits : 0));
            struct tt_read_result repeated;
            struct tt_read_lifecycle unchanged = s;
            assert(tt_read_snapshot(&s,1,s.request_id,&repeated));
            assert(!memcmp(&out,&repeated,sizeof out));
            assert(!memcmp(&s,&unchanged,sizeof s));
        }
    }
    s.phase=99; out=before; saved=s;
    assert(!tt_read_snapshot(&s,100,s.request_id,&out));
    assert(!memcmp(&out,&before,sizeof out) && !memcmp(&s,&saved,sizeof s));
    return 0;
}
