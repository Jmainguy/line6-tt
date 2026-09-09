/* Offline final callback result translation. The caller MUST branch on the
 * returned claimed flag, not on *stock_result: claimed rejection is zero in
 * the stock ABI but must not fall through to bridge/monitor/stock dispatch.
 * Stock task 10012dde tests nonzero before priming, then exact 1 only at
 * 10012e06. Never pass a negative/other nonzero rejection to that path:
 * it can queue IN data before the subsequent stall. See pinned execution
 * tests/test_stock_metadata_prime.py. This helper itself is not dispatch.
 */
#ifndef TT_READER_VENDOR_RESULT_H
#define TT_READER_VENDOR_RESULT_H
#include <stdint.h>
static inline int tt_reader_vendor_result(int router_result,
        uint16_t *actual,int *stock_result) {
    if (router_result==0) return 0;
    /* Trusted caller must provide stock_result; no backend invocation here. */
    *stock_result=router_result==1?1:0;
    if (router_result!=1 && actual) *actual=0;
    return 1;
}
#endif
