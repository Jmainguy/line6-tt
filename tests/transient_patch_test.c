#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "../firmware/tt-transient-patch.h"

static uint8_t memory[32]; static uint32_t enters,leaves,barriers;
static uint32_t enter(void){++enters;return 0x55;} static void leave(uint32_t v){assert(v==0x55);++leaves;}
static void barrier(void){++barriers;}
static struct tt_transient_patch patch(uint32_t off,uint8_t old,uint8_t next){
 struct tt_transient_patch p={0};p.address=memory+off;p.length=1;p.expected[0]=old;p.replacement[0]=next;return p;
}
int main(void){
 struct tt_transient_patch_result r;memset(memory,0xaa,sizeof memory);
 struct tt_transient_patch p[3]={patch(2,0xaa,1),patch(7,0xaa,2),patch(9,0xaa,3)};
 assert(tt_transient_patch_install(p,3,enter,leave,barrier,&r)==0);
 assert(r.checked_mask==7&&r.installed_mask==7&&r.restored_mask==0&&memory[2]==1&&memory[7]==2&&memory[9]==3);
 assert(tt_transient_patch_restore(p,3,enter,leave,barrier,&r)==0);
 assert(r.checked_mask==7&&r.restored_mask==7&&memory[2]==0xaa&&memory[7]==0xaa&&memory[9]==0xaa);
 p[1].expected[0]=0xbb;
 assert(tt_transient_patch_install(p,3,enter,leave,barrier,&r)==2);
 assert(r.checked_mask==1&&r.installed_mask==0&&r.failed_index==1&&memory[2]==0xaa);
 p[1]=patch(2,0xaa,2);
 assert(tt_transient_patch_install(p,3,enter,leave,barrier,&r)==1);
 assert(enters==3&&leaves==3&&barriers==6);return 0;
}
