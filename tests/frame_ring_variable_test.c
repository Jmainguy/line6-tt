#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "tt-frame-ring.h"
static unsigned barriers;
static void barrier(void){++barriers;}
static void init(uint32_t m[8],uint32_t cursor,uint32_t occupied){
    memset(m,0,32);m[0]=0x10008a0c;m[1]=512;m[2]=(cursor-occupied)&511u;
    m[3]=cursor&511u;m[4]=cursor-occupied;m[5]=cursor-occupied;
    m[6]=cursor;m[7]=cursor;
}
int main(void){
    struct tt_frame_admission owner={0};uint32_t m[8];uint8_t ring[512]={0},frame[408];
    for(unsigned i=0;i<408;++i)frame[i]=(uint8_t)(i^0x5a);
    init(m,400,0);barriers=0;
    assert(tt_frame_ring_submit_bounded(&owner,m,ring,frame,408,barrier)==408);
    assert(m[3]==296&&m[6]==808&&m[7]==808&&barriers==1&&!owner.poisoned);
    for(unsigned i=0;i<408;++i)assert(ring[(400+i)&511u]==frame[i]);
    owner=(struct tt_frame_admission){0};init(m,104,104);uint32_t before[8];memcpy(before,m,32);
    assert(tt_frame_ring_submit_bounded(&owner,m,ring,frame,408,barrier)==408);
    owner=(struct tt_frame_admission){0};init(m,105,105);memcpy(before,m,32);
    assert(tt_frame_ring_submit_bounded(&owner,m,ring,frame,408,barrier)==TT_RING_BUSY&&!memcmp(m,before,32));
    owner=(struct tt_frame_admission){0};init(m,0,0);
    assert(tt_frame_ring_submit_bounded(&owner,m,ring,frame,0,barrier)==TT_RING_INVALID);
    assert(tt_frame_ring_submit_bounded(&owner,m,ring,frame,409,barrier)==TT_RING_INVALID);
    m[0]=0;assert(tt_frame_ring_submit_bounded(&owner,m,ring,frame,408,barrier)==TT_RING_INVALID&&owner.poisoned);
    return 0;
}
