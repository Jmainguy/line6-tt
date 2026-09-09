#include <assert.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <string.h>

static uint8_t fake_store[1024*512];
static int32_t fake_sd_read(uint8_t *out,uint32_t absolute_sector){
    if(absolute_sector<0x4a001||absolute_sector>=0x4a001+1024)return -7;
    memcpy(out,fake_store+(absolute_sector-0x4a001)*512,512);return 0;
}

static int32_t fake_info(uint32_t index,uint32_t *record){
    if(index!=7)return -9;
    record[0]=0x55667788;record[1]=0x11223344;
    record[4]=4;memcpy(record+5,"Test",4);return 0;
}
static int32_t fake_checksum(uint32_t index,uint32_t *out){if(index!=7)return -9;*out=0xaabbccdd;return 0;}
static int32_t fake_size(uint32_t index,uint32_t *out){if(index!=7)return -9;*out=3817;return 0;}
static void fake_delay(uint32_t ticks){(void)ticks;}
static int32_t fake_upload(uint32_t index,void *port,uint32_t total);
static uint32_t fake_selection=3,fake_move_source=0xffffffffu,fake_move_destination=0xffffffffu;
static int32_t fake_move(uint32_t source,uint32_t destination){fake_move_source=source;fake_move_destination=destination;return 0;}
static int32_t fake_activate(uint32_t index){fake_selection=index;return 0;}
#define MONITOR_HOST_TEST
#define TT_LIBRARIAN_INFO_CALL fake_info
#define TT_LIBRARIAN_CHECKSUM_CALL fake_checksum
#define TT_LIBRARIAN_SIZE_CALL fake_size
#define TT_LIBRARIAN_SD_READ fake_sd_read
#define TT_LIBRARIAN_DELAY fake_delay
#define TT_LIBRARIAN_UPLOAD_CALL fake_upload
#define TT_LIBRARIAN_MOVE_CALL fake_move
#define TT_LIBRARIAN_ACTIVATE_CALL fake_activate
#define TT_LIBRARIAN_SELECTION() fake_selection
#include "../firmware/phase10-librarian-agent.c"

static uint8_t uploaded[4096];
static int32_t fake_upload(uint32_t index,void *port,uint32_t total){
    if(index!=7||total>sizeof(uploaded))return -9;
    void **vtable=*(void ***)port;
    int32_t (*read_fn)(void *,uint8_t *,uint32_t)=(int32_t (*)(void *,uint8_t *,uint32_t))vtable[0];
    uint32_t offset=0;
    while(offset<total){uint32_t n=total-offset;if(n>64)n=64;
        int32_t result=read_fn(port,uploaded+offset,n);if(result!=(int32_t)n)return result;offset+=n;}
    return 0;
}

static void *run_worker(void *unused){(void)unused;worker_step();return 0;}

static void put(uint8_t *p,uint32_t v){memcpy(p,&v,4);}
int main(void){
    for(uint32_t copy_index=0;copy_index<2;++copy_index){
        uint8_t *directory=fake_store+copy_index*1024;
        put(directory+4+(7+10)*8,4);put(directory+4+(7+10)*8+4,5);
        put(directory,crc32(directory+4,1016));
    }
    memcpy(fake_store+4*512,"hello",5);
    struct tt_agent_mailbox mailbox={TT_AGENT_MAILBOX_MAGIC,TT_AGENT_ABI_VERSION,1,0,0,0,0,0};
    uint8_t data[64]={0};uint32_t length=0;
    assert(tt_phase10_librarian(&mailbox,TT_AGENT_CMD_START,data,&length)==0);
    length=20;assert(tt_phase10_librarian(&mailbox,LIB_CAPABILITIES,data,&length)==0);
    assert(length==20&&!memcmp(data,"LBR1",4)&&get32(data+4)==4&&get32(data+12)==32&&get32(data+16)==31);
    length=12;assert(tt_phase10_librarian(&mailbox,LIB_PREPARE,data,&length)==0);
    assert(length==12&&!memcmp(data,"LBRW",4)&&get32(data+4)==0&&get32(data+8)==1);
    memset(data,0,sizeof(data));memcpy(data,"LBRQ",4);put(data+4,1);put(data+8,0x12345678);
    put(data+12,LIB_INFO);put(data+16,7);put(data+20,0);put(data+24,28);put(data+28,crc32(data,28));
    length=32;assert(tt_phase10_librarian(&mailbox,LIB_SUBMIT,data,&length)==0&&length==0);
    length=32;assert(tt_phase10_librarian(&mailbox,LIB_STATUS,data,&length)==0);
    assert(length==32&&!memcmp(data,"LBRT",4)&&get32(data+4)==1&&get32(data+12)==0);
    length=64;assert(tt_phase10_librarian(&mailbox,LIB_RESPONSE,data,&length)==3);
    worker_step();
    length=32;assert(tt_phase10_librarian(&mailbox,LIB_STATUS,data,&length)==0);
    assert(get32(data+4)==0&&get32(data+8)==0&&get32(data+12)==60);
    length=64;assert(tt_phase10_librarian(&mailbox,LIB_RESPONSE,data,&length)==0);
    assert(length==60&&!memcmp(data,"LBRS",4)&&get32(data+8)==0x12345678&&get32(data+16)==28);
    assert(get32(data+24)==28&&get32(data+28)==0&&get32(data+32)==0x55667788);
    assert(get32(data+36)==0x11223344&&get32(data+40)==0xaabbccdd&&get32(data+44)==3817);
    assert(get32(data+48)==4&&!memcmp(data+52,"Test",4)&&get32(data+56)==crc32(data,56));
    /* Same request is idempotent; response remains byte-identical. */
    uint8_t saved[60];memcpy(saved,data,60);length=64;
    assert(tt_phase10_librarian(&mailbox,LIB_RESPONSE,data,&length)==0&&!memcmp(saved,data,60));
    /* Fixed-store reads validate both directory copies and preserve offset. */
    memset(data,0,64);memcpy(data,"LBRQ",4);put(data+4,1);put(data+8,0xabcdef01);
    put(data+12,LIB_FILE_CHUNK);put(data+16,7);put(data+20,1);put(data+24,3);
    put(data+28,crc32(data,28));length=32;
    assert(tt_phase10_librarian(&mailbox,LIB_SUBMIT,data,&length)==0);
    worker_step();
    length=64;assert(tt_phase10_librarian(&mailbox,LIB_RESPONSE,data,&length)==0);
    assert(length==35&&get32(data+12)==0&&get32(data+16)==5&&get32(data+20)==1);
    assert(get32(data+24)==3&&!memcmp(data+28,"ell",3)&&get32(data+31)==crc32(data,31));
    fake_store[1024+4+(7+10)*8] ^= 1; /* divergent valid-copy entry is rejected */
    put(fake_store+1024,crc32(fake_store+1028,1016));
    memset(data,0,64);memcpy(data,"LBRQ",4);put(data+4,1);put(data+8,2);
    put(data+12,LIB_FILE_CHUNK);put(data+16,7);put(data+24,1);put(data+28,crc32(data,28));
    length=32;assert(tt_phase10_librarian(&mailbox,LIB_SUBMIT,data,&length)==0);
    worker_step();
    length=64;assert(tt_phase10_librarian(&mailbox,LIB_RESPONSE,data,&length)==0);
    assert(length==32&&(int32_t)get32(data+12)==LIB_DIRECTORY&&get32(data+24)==0);
    /* Upload uses a worker-owned streaming port and accepts only exact sequential chunks. */
    uint8_t payload[93];for(uint32_t i=0;i<sizeof(payload);++i)payload[i]=(uint8_t)(i^0x5a);
    memset(data,0,64);memcpy(data,"LBBW",4);put(data+4,1);put(data+8,0x76543210);put(data+12,7);
    put(data+16,sizeof(payload));put(data+20,crc32(payload,sizeof(payload)));length=24;
    assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_BEGIN,data,&length)==0&&length==0);
    pthread_t thread;assert(pthread_create(&thread,0,run_worker,0)==0);
    do{sched_yield();length=40;assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_STATUS,data,&length)==0);}while(get32(data+28)==0);
    memset(data,0,64);memcpy(data,"LBDC",4);put(data+4,1);put(data+8,0x76543210);put(data+12,1);put(data+16,1);
    data[20]=0xaa;put(data+21,crc32(data,21));length=25;
    assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_CHUNK,data,&length)==7); /* non-sequential */
    put(data+12,0);put(data+21,0);length=25;
    assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_CHUNK,data,&length)==3); /* corrupt frame CRC */
    uint32_t offset=0;
    while(offset<sizeof(payload)){
        do{sched_yield();length=40;assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_STATUS,data,&length)==0);}while(get32(data+24)!=0);
        uint32_t n=sizeof(payload)-offset;if(n>LIB_UPLOAD_CHUNK_BYTES)n=LIB_UPLOAD_CHUNK_BYTES;
        memset(data,0,64);memcpy(data,"LBDC",4);put(data+4,1);put(data+8,0x76543210);put(data+12,offset);put(data+16,n);
        memcpy(data+20,payload+offset,n);put(data+20+n,crc32(data,20+n));length=24+n;
        assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_CHUNK,data,&length)==0&&length==0);offset+=n;
    }
    assert(pthread_join(thread,0)==0);assert(!memcmp(uploaded,payload,sizeof(payload)));
    length=64;assert(tt_phase10_librarian(&mailbox,LIB_RESPONSE,data,&length)==0);
    assert(length==24&&!memcmp(data,"LBWU",4)&&get32(data+8)==0x76543210&&(int32_t)get32(data+12)==0);
    assert(get32(data+16)==sizeof(payload)&&get32(data+20)==crc32(payload,sizeof(payload)));
    memset(data,0,12);memcpy(data,"LBWC",4);put(data+4,1);put(data+8,0x76543210);length=12;
    assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_CLEAR,data,&length)==0&&length==0);
    /* A starved worker has an explicit transaction-bound cancellation path. */
    memset(data,0,64);memcpy(data,"LBBW",4);put(data+4,1);put(data+8,0x10203040);put(data+12,7);
    put(data+16,10);put(data+20,0);length=24;
    assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_BEGIN,data,&length)==0);
    assert(pthread_create(&thread,0,run_worker,0)==0);
    do{sched_yield();length=40;assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_STATUS,data,&length)==0);}while(get32(data+28)==0);
    memset(data,0,12);memcpy(data,"LBWA",4);put(data+4,1);put(data+8,0x10203040);length=12;
    assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_CANCEL,data,&length)==0&&length==0);
    assert(pthread_join(thread,0)==0);length=64;
    assert(tt_phase10_librarian(&mailbox,LIB_RESPONSE,data,&length)==0&&(int32_t)get32(data+12)==LIB_UPLOAD_ABORT);
    memset(data,0,12);memcpy(data,"LBWC",4);put(data+4,1);put(data+8,0x10203040);length=12;
    assert(tt_phase10_librarian(&mailbox,LIB_UPLOAD_CLEAR,data,&length)==0);
    /* Stock move/activation execute only in the worker and bind their replies. */
    memset(data,0,64);memcpy(data,"LBMV",4);put(data+4,1);put(data+8,0x11112222);put(data+12,LIB_BANK_MOVE);
    put(data+16,7);put(data+20,42);put(data+24,crc32(data,24));length=28;
    assert(tt_phase10_librarian(&mailbox,LIB_BANK_SUBMIT,data,&length)==0&&length==0);
    worker_step();assert(fake_move_source==7&&fake_move_destination==42);
    length=64;assert(tt_phase10_librarian(&mailbox,LIB_RESPONSE,data,&length)==0);
    assert(length==24&&!memcmp(data,"LBWO",4)&&get32(data+8)==0x11112222&&get32(data+12)==LIB_BANK_MOVE);
    assert((int32_t)get32(data+16)==0&&get32(data+20)==3);
    memset(data,0,64);memcpy(data,"LBMV",4);put(data+4,1);put(data+8,0x33334444);put(data+12,LIB_BANK_ACTIVATE);
    put(data+16,87);put(data+20,0);put(data+24,crc32(data,24));length=28;
    assert(tt_phase10_librarian(&mailbox,LIB_BANK_SUBMIT,data,&length)==0);
    worker_step();assert(fake_selection==87);length=64;
    assert(tt_phase10_librarian(&mailbox,LIB_RESPONSE,data,&length)==0);
    assert(length==24&&get32(data+8)==0x33334444&&get32(data+12)==LIB_BANK_ACTIVATE&&get32(data+20)==87);
    length=12;assert(tt_phase10_librarian(&mailbox,LIB_SELECTION,data,&length)==0);
    assert(length==12&&!memcmp(data,"LBSL",4)&&get32(data+4)==1&&get32(data+8)==87);
    memset(data,0,28);memcpy(data,"LBMV",4);put(data+4,1);put(data+8,1);put(data+12,LIB_BANK_MOVE);
    put(data+16,100);put(data+20,0);put(data+24,crc32(data,24));length=28;
    assert(tt_phase10_librarian(&mailbox,LIB_BANK_SUBMIT,data,&length)==3);
    /* Corrupt CRC and unsupported file access fail closed. */
    memset(data,0,64);memcpy(data,"LBRQ",4);put(data+4,1);put(data+8,1);put(data+12,LIB_INFO);
    put(data+16,7);put(data+24,1);length=32;assert(tt_phase10_librarian(&mailbox,LIB_SUBMIT,data,&length)==3);
    length=8;assert(tt_phase10_librarian(&mailbox,LIB_RETIRE,data,&length)==0&&!memcmp(data,"LBRX",4));
    worker_step();
    length=32;assert(tt_phase10_librarian(&mailbox,LIB_STATUS,data,&length)==0&&get32(data+24)==1&&get32(data+28)==1);
    length=0;assert(tt_phase10_librarian(&mailbox,TT_AGENT_CMD_STOP,data,&length)==0&&mailbox.state==0);
    /* Retirement is also clean when worker preparation never succeeded/ran. */
    assert(tt_phase10_librarian(&mailbox,TT_AGENT_CMD_START,data,&length)==0);
    length=8;assert(tt_phase10_librarian(&mailbox,LIB_RETIRE,data,&length)==0&&get32(data+4)==0);
    length=32;assert(tt_phase10_librarian(&mailbox,LIB_STATUS,data,&length)==0&&get32(data+24)==1&&get32(data+28)==1);
    length=0;assert(tt_phase10_librarian(&mailbox,TT_AGENT_CMD_STOP,data,&length)==0&&mailbox.state==0);
    return 0;
}
