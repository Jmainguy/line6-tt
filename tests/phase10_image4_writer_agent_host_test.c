#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>

enum { TEST_SECTORS=333, TEST_ACTIVE=0x29000, TEST_STAGE=0x50000 };
static uint8_t active[TEST_SECTORS][512],stage[TEST_SECTORS][512];
static int test_read(uint8_t *out,uint32_t sector){
    if(sector>=TEST_ACTIVE&&sector<TEST_ACTIVE+TEST_SECTORS)memcpy(out,active[sector-TEST_ACTIVE],512);
    else if(sector>=TEST_STAGE&&sector<TEST_STAGE+TEST_SECTORS)memcpy(out,stage[sector-TEST_STAGE],512);
    else return -1;
    return 0;
}
static int test_write(const uint8_t *in,uint32_t sector){
    if(sector>=TEST_ACTIVE&&sector<TEST_ACTIVE+TEST_SECTORS)memcpy(active[sector-TEST_ACTIVE],in,512);
    else if(sector>=TEST_STAGE&&sector<TEST_STAGE+TEST_SECTORS)memcpy(stage[sector-TEST_STAGE],in,512);
    else return -1;
    return 0;
}
#define MONITOR_HOST_TEST 1
#define TT_I4_READ(out,sector) test_read((out),(sector))
#define TT_I4_WRITE(in,sector) test_write((in),(sector))
#include "../firmware/phase10-image4-writer-agent.c"

static void p32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static void make_image(uint8_t image[TEST_SECTORS][512],uint32_t crc){
    memset(image,0,TEST_SECTORS*512);p32(image[0],SLOT_MAGIC);p32(image[0]+4,VERSION_261);
    p32(image[0]+8,crc);p32(image[0]+12,PAYLOAD_SIZE);
}
static uint32_t call(uint32_t cmd,uint8_t *data,uint32_t n){
    struct tt_agent_mailbox m={TT_AGENT_MAILBOX_MAGIC,1,1,0,0,0,0,0};
    return tt_phase10_image4_writer(&m,cmd,data,&n);
}
int main(int argc,char **argv){
    assert(argc==2);
    uint8_t data[64]={0};make_image(active,STOCK_CRC);
    uint32_t n=0;struct tt_agent_mailbox m={TT_AGENT_MAILBOX_MAGIC,1,1,0,0,0,0,0};
    assert(tt_phase10_image4_writer(&m,0,data,&n)==0);
    n=32;assert(tt_phase10_image4_writer(&m,CMD_INFO,data,&n)==0&&n==32&&!memcmp(data,"I4W1",4));
    n=64;assert(tt_phase10_image4_writer(&m,CMD_READ_BASE,data,&n)==0&&get32(data)==SLOT_MAGIC);
    /* Bad active binding fails closed before staging. */
    p32(data,TOTAL_SIZE);p32(data+4,CANDIDATE_CRC);p32(data+8,CANDIDATE_CRC);n=12;
    assert(tt_phase10_image4_writer(&m,CMD_BEGIN,data,&n)==E_ACTIVE&&s.state==IDLE);
    /* Correct binding accepts; malformed ordering and commit are rejected. */
    p32(data,TOTAL_SIZE);p32(data+4,CANDIDATE_CRC);p32(data+8,STOCK_CRC);n=12;
    assert(tt_phase10_image4_writer(&m,CMD_BEGIN,data,&n)==0&&s.state==RECEIVING);
    memset(data,0,9);p32(data,1);p32(data+4,1);n=9;
    assert(tt_phase10_image4_writer(&m,CMD_WRITE,data,&n)==E_SEQUENCE);
    p32(data,COMMIT_WORD);n=4;assert(tt_phase10_image4_writer(&m,CMD_COMMIT,data,&n)==E_STATE);
    p32(data,ABORT_WORD);n=4;assert(tt_phase10_image4_writer(&m,CMD_ABORT,data,&n)==0&&s.state==IDLE);
    /* Exercise the full candidate transaction with the pinned real payload. */
    uint8_t envelope[TEST_SECTORS][512];memset(envelope,0,sizeof(envelope));
    FILE *f=fopen(argv[1],"rb");assert(f);assert(fread(envelope[1],1,PAYLOAD_SIZE,f)==PAYLOAD_SIZE);
    assert(fgetc(f)==EOF);fclose(f);p32(envelope[0],SLOT_MAGIC);p32(envelope[0]+4,VERSION_261);
    p32(envelope[0]+8,CANDIDATE_CRC);p32(envelope[0]+12,PAYLOAD_SIZE);
    p32(data,TOTAL_SIZE);p32(data+4,CANDIDATE_CRC);p32(data+8,STOCK_CRC);n=12;
    assert(tt_phase10_image4_writer(&m,CMD_BEGIN,data,&n)==0);
    for(uint32_t off=0;off<TOTAL_SIZE;){uint32_t take=TOTAL_SIZE-off;if(take>CHUNK_BYTES)take=CHUNK_BYTES;
        p32(data,off);p32(data+4,take);memcpy(data+8,(uint8_t *)envelope+off,take);n=8+take;
        assert(tt_phase10_image4_writer(&m,CMD_WRITE,data,&n)==0);off+=take;}
    p32(data,VERIFY_WORD);n=4;assert(tt_phase10_image4_writer(&m,CMD_VERIFY,data,&n)==0&&s.state==VERIFIED&&s.observed_crc==CANDIDATE_CRC);
    p32(data,COMMIT_WORD);n=4;assert(tt_phase10_image4_writer(&m,CMD_COMMIT,data,&n)==0&&s.state==COMMITTED);
    assert(!memcmp(active,envelope,TOTAL_SIZE));
    (void)call;return 0;
}
