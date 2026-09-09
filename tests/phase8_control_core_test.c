#include <assert.h>
#include <stdint.h>
#include "phase8-control-core.h"

static volatile uint8_t shadow;
static uint32_t calls[30], call_count, delayed;
static int32_t fail_call;
static int32_t write_property(uint32_t service,uint32_t property,uint32_t value) {
    calls[call_count*3]=service;calls[call_count*3+1]=property;calls[call_count*3+2]=value;
    ++call_count;if((int32_t)call_count==fail_call)return -21;return 0;
}
static void delay(uint32_t ticks){delayed=ticks;}
static void reset(uint8_t value){shadow=value;call_count=delayed=0;fail_call=-1;}
int main(void) {
    struct tt_pulse_result r;
    reset(0);assert(tt_bounded_boolean_pulse(&shadow,0x240,1,25,write_property,delay,&r)==0);
    assert(shadow==0&&call_count==2&&delayed==25&&r.set_shadow==1&&r.restored_shadow==0);
    assert(calls[0]==1&&calls[1]==0x240&&calls[2]==1&&calls[5]==0);
    reset(1);assert(tt_bounded_boolean_pulse(&shadow,0x240,0,1024,write_property,delay,&r)==0);
    assert(shadow==1&&delayed==1024);
    reset(0);fail_call=1;assert(tt_bounded_boolean_pulse(&shadow,0x240,1,1,write_property,delay,&r)==6);
    assert(shadow==0&&call_count==2&&delayed==0);
    reset(0);fail_call=2;assert(tt_bounded_boolean_pulse(&shadow,0x240,1,1,write_property,delay,&r)==5);
    assert(shadow==0&&call_count==2);
    reset(2);assert(tt_bounded_boolean_pulse(&shadow,0x240,1,1,write_property,delay,&r)==4);
    reset(0);assert(tt_bounded_boolean_pulse(&shadow,0x240,2,1,write_property,delay,&r)==3);
    assert(tt_bounded_boolean_pulse(&shadow,0x240,1,0,write_property,delay,&r)==3);
    assert(tt_bounded_boolean_pulse(&shadow,0x240,1,1025,write_property,delay,&r)==3);
    static const uint32_t properties[5]={0x240,0x23f,0x23e,0x23d,0x242};
    volatile uint8_t group[5]={1,0,1,1,0};
    struct tt_boolean_group_result g;
    call_count=delayed=0;fail_call=-1;
    assert(tt_bounded_boolean_group_disable(group,properties,5,64,
        write_property,delay,&g)==0);
    assert(g.original_mask==13&&g.set_verified_mask==31&&
        g.restore_verified_mask==31&&delayed==64&&call_count==10);
    for(uint32_t i=0;i<5;++i)assert(group[i]==((13u>>i)&1u));
    assert(calls[0]==1&&calls[1]==0x240&&calls[2]==0);
    assert(calls[15]==1&&calls[16]==0x242&&calls[17]==0);
    assert(calls[18]==1&&calls[19]==0x23d&&calls[20]==1);
    call_count=delayed=0;fail_call=3;
    assert(tt_bounded_boolean_group_disable(group,properties,5,64,
        write_property,delay,&g)==6);
    assert(delayed==0&&g.first_set_error==-21&&g.restore_verified_mask==31);
    for(uint32_t i=0;i<5;++i)assert(group[i]==((13u>>i)&1u));
    group[2]=2;call_count=delayed=0;fail_call=-1;
    assert(tt_bounded_boolean_group_disable(group,properties,5,64,
        write_property,delay,&g)==4&&call_count==0);
    return 0;
}
