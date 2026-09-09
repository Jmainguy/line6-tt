#include <assert.h>
#include <limits.h>
#include "tt-reader-vendor-result.h"
int main(void) {
    int stock=99;
    uint16_t actual=36;
    assert(!tt_reader_vendor_result(0,&actual,&stock));
    assert(stock==99 && actual==36);
    assert(tt_reader_vendor_result(1,&actual,&stock));
    assert(stock==1 && actual==36);
    int failures[]={-1,-2,2,16,INT_MIN,INT_MAX};
    for(unsigned i=0;i<sizeof failures/sizeof failures[0];++i) {
        stock=99; actual=36;
        assert(tt_reader_vendor_result(failures[i],&actual,&stock));
        assert(stock==0 && actual==0);
        assert(tt_reader_vendor_result(failures[i],0,&stock));
        assert(stock==0);
    }
    /* The stock callback's success is bool 1; an owned failure must exit
     * before alternate dispatch even though its stock result is bool 0. */
    unsigned fallthrough=0;
    for(int result=-1;result<=1;++result) {
        if(!tt_reader_vendor_result(result,&actual,&stock)) ++fallthrough;
        else assert(stock==(result==1));
    }
    assert(fallthrough==1);
}
