#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "tt-model-reply.h"

static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
int main(void){
    uint8_t record[16]={0},payload[512]={0};int32_t error=99;
    put32(record,0x80000001u);put32(record+8,0x20001000u);put32(record+12,512);
    assert(tt_model_reply_route(0x80000001u,0x10003f60u,record,0x20001000u,payload,512,&error)==TT_MODEL_REPLY_COMPLETE&&error==0);
    assert(tt_model_reply_route(0x80000001u,0x10003f61u,record,0x20001000u,payload,512,&error)==TT_MODEL_REPLY_STOCK);
    put32(record,7);assert(tt_model_reply_route(0x80000001u,0x10003f60u,record,0x20001000u,payload,512,&error)==TT_MODEL_REPLY_STOCK);
    put32(record,0x80000002u);assert(tt_model_reply_route(0x80000001u,0x10003f60u,record,0x20001000u,payload,512,&error)==TT_MODEL_REPLY_IGNORED);
    put32(record,0x80000001u);put32(record+4,4);assert(tt_model_reply_route(0x80000001u,0x10003f60u,record,0x20001000u,payload,512,&error)==TT_MODEL_REPLY_MALFORMED);
    put32(record+4,0xfffffffbu);assert(tt_model_reply_route(0x80000001u,0x10003f60u,record,0x20001000u,payload,512,&error)==TT_MODEL_REPLY_ERROR&&error==-5);
    put32(record+4,0);put32(record+8,0x20001004u);assert(tt_model_reply_route(0x80000001u,0x10003f60u,record,0x20001000u,payload,512,&error)==TT_MODEL_REPLY_MALFORMED);
    put32(record+8,0x20001000u);put32(record+12,511);assert(tt_model_reply_route(0x80000001u,0x10003f60u,record,0x20001000u,payload,512,&error)==TT_MODEL_REPLY_MALFORMED);
    return 0;
}
