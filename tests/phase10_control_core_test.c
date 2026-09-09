#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "phase10-control-core.h"

static uint32_t values[8], reads, writes, delays;
static int32_t read_error, write_error;
static int suppress_write;

static int32_t read_value(uint32_t selector, uint32_t *value) {
    ++reads;
    if (read_error) return read_error;
    *value = values[selector];
    return 0;
}
static int32_t write_value(uint32_t selector, uint32_t value) {
    ++writes;
    if (write_error) { int32_t out=write_error; write_error=0; return out; }
    if (!suppress_write) values[selector]=value;
    return 0;
}
static void delay(uint32_t ticks) { if (ticks == 64) ++delays; }
static void reset(void) {
    memset(values,0,sizeof(values));reads=writes=delays=0;
    read_error=write_error=0;suppress_write=0;
}
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"line %d: %s\n",__LINE__,#x); return 1; } } while(0)

int main(void) {
    struct tt_scalar_journal j={0};
    reset();values[2]=1;
    CHECK(tt_scalar_set_journaled(&j,2,0,1,64,read_value,write_value,delay)==TT_CONTROL_OK);
    CHECK(j.valid&&j.original==1&&j.applied==0&&values[2]==0);
    CHECK(tt_scalar_set_journaled(&j,2,1,1,64,read_value,write_value,delay)==TT_CONTROL_OK);
    CHECK(j.original==1&&j.applied==1); /* first original survives repeated sets */
    CHECK(tt_scalar_restore(&j,2,1,64,read_value,write_value,delay)==TT_CONTROL_OK);
    CHECK(!j.valid&&values[2]==1);

    reset();memset(&j,0,sizeof(j));values[1]=0;write_error=-9;
    CHECK(tt_scalar_set_journaled(&j,1,1,1,64,read_value,write_value,delay)==TT_CONTROL_WRITE_FAILED);
    CHECK(!j.valid&&values[1]==0&&j.restore_status==0);

    reset();memset(&j,0,sizeof(j));values[3]=1;suppress_write=1;
    CHECK(tt_scalar_set_journaled(&j,3,0,1,64,read_value,write_value,delay)==TT_CONTROL_READBACK_FAILED);
    CHECK(!j.valid&&values[3]==1);

    reset();memset(&j,0,sizeof(j));values[4]=0;write_error=-7;suppress_write=1;
    /* First write fails, then compensation write succeeds but suppressed;
     * readback equals the original zero, so restoration is still verified. */
    CHECK(tt_scalar_set_journaled(&j,4,1,1,64,read_value,write_value,delay)==TT_CONTROL_WRITE_FAILED);
    CHECK(!j.valid);

    reset();memset(&j,0,sizeof(j));values[5]=24;
    CHECK(tt_scalar_set_journaled(&j,5,12,24,64,read_value,write_value,delay)==TT_CONTROL_OK);
    write_error=-5;
    CHECK(tt_scalar_restore(&j,5,24,64,read_value,write_value,delay)==TT_CONTROL_COMPENSATION_FAILED);
    CHECK(j.valid&&j.original==24); /* STOP must remain blocked */
    CHECK(tt_scalar_restore(&j,5,24,64,read_value,write_value,delay)==TT_CONTROL_OK);
    CHECK(!j.valid&&values[5]==24);

    reset();memset(&j,0,sizeof(j));
    CHECK(tt_scalar_set_journaled(&j,0,25,24,64,read_value,write_value,delay)==TT_CONTROL_INVALID);
    CHECK(!reads&&!writes&&!j.valid);
    puts("phase10 control core: all tests passed");
    return 0;
}
