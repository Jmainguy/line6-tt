#include "tt-transient-patch.h"

enum { TT_PATCH_OK=0, TT_PATCH_BAD_ARGUMENT=1, TT_PATCH_ORIGINAL_MISMATCH=2,
       TT_PATCH_WRITE_VERIFY_FAILED=3, TT_PATCH_RESTORE_VERIFY_FAILED=4 };

static int same(const volatile uint8_t *a,const uint8_t *b,uint32_t n) {
    for(uint32_t i=0;i<n;++i) if(a[i]!=b[i]) return 0;
    return 1;
}
static void copy(volatile uint8_t *a,const uint8_t *b,uint32_t n) {
    for(uint32_t i=0;i<n;++i) a[i]=b[i];
}
static int valid(const struct tt_transient_patch *p,uint32_t count) {
    if(!p||!count||count>TT_TRANSIENT_PATCH_MAX)return 0;
    for(uint32_t i=0;i<count;++i) {
        if(!p[i].address||!p[i].length||p[i].length>TT_TRANSIENT_PATCH_BYTES_MAX)
            return 0;
        uintptr_t a=(uintptr_t)p[i].address,b=a+p[i].length;
        if(b<a)return 0;
        for(uint32_t j=0;j<i;++j){
            uintptr_t c=(uintptr_t)p[j].address,d=c+p[j].length;
            if(a<d&&c<b)return 0;
        }
    }
    return 1;
}

uint32_t tt_transient_patch_install(const struct tt_transient_patch *p,uint32_t count,
    tt_patch_enter_critical_fn enter,tt_patch_leave_critical_fn leave,
    tt_patch_barrier_fn barrier,struct tt_transient_patch_result *r) {
    if(!r)return TT_PATCH_BAD_ARGUMENT;
    r->checked_mask=r->installed_mask=r->restored_mask=0;r->failed_index=UINT32_MAX;
    if(!valid(p,count)||!enter||!leave||!barrier)return TT_PATCH_BAD_ARGUMENT;
    uint32_t saved=enter();
    for(uint32_t i=0;i<count;++i){
        if(!same(p[i].address,p[i].expected,p[i].length)){
            r->failed_index=i;leave(saved);return TT_PATCH_ORIGINAL_MISMATCH;
        }
        r->checked_mask|=1u<<i;
    }
    for(uint32_t i=0;i<count;++i){
        copy(p[i].address,p[i].replacement,p[i].length);barrier();
        if(!same(p[i].address,p[i].replacement,p[i].length)){
            r->failed_index=i;
            for(uint32_t j=i+1;j>0;--j){uint32_t k=j-1;
                copy(p[k].address,p[k].expected,p[k].length);barrier();
                if(same(p[k].address,p[k].expected,p[k].length))r->restored_mask|=1u<<k;}
            leave(saved);return TT_PATCH_WRITE_VERIFY_FAILED;
        }
        r->installed_mask|=1u<<i;
    }
    leave(saved);return TT_PATCH_OK;
}

uint32_t tt_transient_patch_restore(const struct tt_transient_patch *p,uint32_t count,
    tt_patch_enter_critical_fn enter,tt_patch_leave_critical_fn leave,
    tt_patch_barrier_fn barrier,struct tt_transient_patch_result *r) {
    if(!r)return TT_PATCH_BAD_ARGUMENT;
    r->checked_mask=r->installed_mask=r->restored_mask=0;r->failed_index=UINT32_MAX;
    if(!valid(p,count)||!enter||!leave||!barrier)return TT_PATCH_BAD_ARGUMENT;
    uint32_t saved=enter();
    for(uint32_t j=count;j>0;--j){uint32_t i=j-1;
        if(!same(p[i].address,p[i].replacement,p[i].length)){
            r->failed_index=i;leave(saved);return TT_PATCH_ORIGINAL_MISMATCH;
        }
        r->checked_mask|=1u<<i;
    }
    for(uint32_t j=count;j>0;--j){uint32_t i=j-1;
        copy(p[i].address,p[i].expected,p[i].length);barrier();
        if(!same(p[i].address,p[i].expected,p[i].length)){
            r->failed_index=i;leave(saved);return TT_PATCH_RESTORE_VERIFY_FAILED;
        }
        r->restored_mask|=1u<<i;
    }
    leave(saved);return TT_PATCH_OK;
}
