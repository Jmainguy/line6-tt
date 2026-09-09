#include <assert.h>
#include "tt-reader-task-list.h"
struct fixture { uint32_t next[16],reads; };
static uint32_t read32(void *context,uintptr_t address) {
    struct fixture *f=context;
    assert(address>=TT_TASK_POOL+0x28u);
    unsigned offset=address-TT_TASK_POOL-0x28u;
    assert(offset%44==0 && offset/44<16);
    assert(++f->reads<=16);
    return f->next[offset/44];
}
int main(void) {
    uint32_t count;
    struct fixture f={{0},0};
    assert(tt_reader_task_list_validate(0,read32,&f,&count) && !count && !f.reads);
    for(unsigned length=1;length<=16;++length) {
        for(unsigned i=0;i<16;++i) f.next[i]=i+1<length?TT_TASK_POOL+(i+1)*44:0;
        f.reads=0;
        assert(tt_reader_task_list_validate(TT_TASK_POOL,read32,&f,&count));
        assert(count==length && f.reads==length);
        for(unsigned cycle=0;cycle<length;++cycle) {
            f.next[length-1]=TT_TASK_POOL+cycle*44;f.reads=0;count=99;
            assert(!tt_reader_task_list_validate(TT_TASK_POOL,read32,&f,&count));
            assert(!count && f.reads==length);
        }
    }
    /* Every byte in/around the pool: only record starts may be read. */
    for(uintptr_t p=TT_TASK_POOL-1;p<=TT_TASK_POOL+16*44;++p) {
        if(p>=TT_TASK_POOL && p<TT_TASK_POOL+16*44 && (p-TT_TASK_POOL)%44==0) continue;
        f.reads=0;
        assert(!tt_reader_task_list_validate(p,read32,&f,&count) && !f.reads);
        f.next[0]=(uint32_t)p;f.reads=0;
        assert(!tt_reader_task_list_validate(TT_TASK_POOL,read32,&f,&count) && f.reads==1);
    }
    assert(!tt_reader_task_list_validate(UINTPTR_MAX,read32,&f,&count));
    assert(!tt_reader_task_list_validate(0,0,&f,&count));
    assert(!tt_reader_task_list_validate(0,read32,&f,0));
}
