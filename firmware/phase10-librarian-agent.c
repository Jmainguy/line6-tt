#include <stdint.h>
#include "tt-agent-abi.h"
#include "tt-crc32.h"

enum { LIB_SUBMIT=0x300u,LIB_RESPONSE=0x301u,LIB_CAPABILITIES=0x302u,
       LIB_PREPARE=0x303u,LIB_STATUS=0x304u,LIB_RETIRE=0x305u,
       LIB_UPLOAD_BEGIN=0x306u,LIB_UPLOAD_CHUNK=0x307u,LIB_UPLOAD_STATUS=0x308u,
       LIB_UPLOAD_CLEAR=0x309u,LIB_UPLOAD_CANCEL=0x30au,
       LIB_BANK_SUBMIT=0x30bu,LIB_SELECTION=0x30cu };
enum { LIB_INFO=1u,LIB_FILE_CHUNK=2u,LIB_MAX_CHUNK=32u,LIB_UPLOAD_CHUNK_BYTES=40u,
       LIB_MAX_PRESET=4096u };
enum { LIB_BANK_MOVE=1u,LIB_BANK_ACTIVATE=2u };
enum { LIB_BAD_FRAME=-1,LIB_SD_READ=-7,LIB_DIRECTORY=-18,LIB_UPLOAD_CRC=-19,
       LIB_UPLOAD_SHORT=-20,LIB_UPLOAD_ABORT=-21 };
enum { STORE_BASE_SECTOR=0x4a001u,STORE_SECTORS=1024u,SECTOR_BYTES=512u };
enum { LIB_STACK_BASE=0x20003800u,LIB_STACK_BYTES=0x800u };

struct librarian_runtime { uint8_t request[32];uint8_t response[64];uint8_t sector[SECTOR_BYTES];
    uint8_t upload_data[LIB_UPLOAD_CHUNK_BYTES];
    uint32_t response_length,pending,busy,task_id,shutdown,retired;
    uint32_t upload_transaction,upload_index,upload_total,upload_expected_crc,upload_crc;
    uint32_t upload_received,upload_consumed,upload_length,upload_position,upload_result,upload_abort; };
__attribute__((section(".agent.runtime"))) static volatile struct librarian_runtime runtime={0};

static uint32_t get32(const uint8_t *p){return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static void copy(uint8_t *d,const uint8_t *s,uint32_t n){while(n--)*d++=*s++;}
static uint32_t crc32(const uint8_t *p,uint32_t n){return ~tt_crc_update(0xffffffffu,p,n);}
static void clear_runtime(void){volatile uint32_t *p=(volatile uint32_t *)&runtime;
    for(uint32_t i=0;i<sizeof(runtime)/4;++i)p[i]=0;}
static void barrier(void){
#ifndef MONITOR_HOST_TEST
    __asm__ volatile("dsb\nisb":::"memory");
#endif
}
static uint32_t enter(void){
#ifdef MONITOR_HOST_TEST
    return 0;
#else
    uint32_t v;__asm__ volatile("mrs %0, primask\ncpsid i":"=r"(v)::"memory");return v;
#endif
}
static void leave(uint32_t value){
#ifndef MONITOR_HOST_TEST
    if(!(value&1u))__asm__ volatile("cpsie i":::"memory");
#else
    (void)value;
#endif
}
#ifndef MONITOR_HOST_TEST
static void delay(uint32_t ticks){typedef void (*fn)(uint32_t);((fn)(uintptr_t)0x100168adu)(ticks);}
#else
#define delay(ticks) TT_LIBRARIAN_DELAY(ticks)
#endif
static int stack_unowned(void){
#ifdef MONITOR_HOST_TEST
    return 1;
#else
    const volatile uint32_t *tasks=(const volatile uint32_t *)0x10007748u;
    for(uint32_t i=0;i<16;++i){const volatile uint32_t *t=tasks+i*11;
        if((t[4]&1u)&&!(t[4]&4u)&&t[0]<LIB_STACK_BASE+LIB_STACK_BYTES&&t[1]>LIB_STACK_BASE)return 0;}
    return 1;
#endif
}

#ifndef TT_LIBRARIAN_SD_READ
typedef int32_t (*sd_read_fn)(void *,uint32_t,uint32_t);
static int32_t sd_read(uint32_t sector){return ((sd_read_fn)(uintptr_t)0x1000d09du)((void *)runtime.sector,sector,1);}
#else
static int32_t sd_read(uint32_t sector){return TT_LIBRARIAN_SD_READ((uint8_t *)runtime.sector,sector);}
#endif

static int32_t store_read(uint32_t offset,uint8_t *out,uint32_t length){
    if(offset>STORE_SECTORS*SECTOR_BYTES||length>STORE_SECTORS*SECTOR_BYTES-offset)return LIB_BAD_FRAME;
    while(length){uint32_t sector=offset/SECTOR_BYTES,within=offset%SECTOR_BYTES,n=SECTOR_BYTES-within;
        if(n>length)n=length;
        if(sd_read(STORE_BASE_SECTOR+sector)<0)return LIB_SD_READ;
        copy(out,(const uint8_t *)runtime.sector+within,n);out+=n;offset+=n;length-=n;}
    return 0;
}

static int32_t directory_crc(uint32_t copy_index,uint32_t *stored,uint32_t *calculated){
    uint32_t base=copy_index*1024u,crc=0xffffffffu;
    if(sd_read(STORE_BASE_SECTOR+base/SECTOR_BYTES)<0)return LIB_SD_READ;
    *stored=get32((const uint8_t *)runtime.sector);crc=tt_crc_update(crc,(const uint8_t *)runtime.sector+4,508);
    if(sd_read(STORE_BASE_SECTOR+base/SECTOR_BYTES+1)<0)return LIB_SD_READ;
    crc=tt_crc_update(crc,(const uint8_t *)runtime.sector,508);*calculated=~crc;return 0;
}

static int32_t preset_entry(uint32_t index,uint32_t *sector,uint32_t *size){
    uint8_t a[8],b[8];uint32_t stored0=0,stored1=0,actual0=0,actual1=0;
    int32_t result=directory_crc(0,&stored0,&actual0);if(result<0)return result;
    result=directory_crc(1,&stored1,&actual1);if(result<0)return result;
    if(stored0!=actual0||stored1!=actual1||stored0!=stored1)return LIB_DIRECTORY;
    uint32_t entry=4u+(index+10u)*8u;
    if(store_read(entry,a,8)<0||store_read(1024u+entry,b,8)<0)return LIB_SD_READ;
    if(a[0]!=b[0]||a[1]!=b[1]||a[2]!=b[2]||a[3]!=b[3]||
       a[4]!=b[4]||a[5]!=b[5]||a[6]!=b[6]||a[7]!=b[7])return LIB_DIRECTORY;
    *sector=get32(a);*size=get32(a+4);
    if(*sector<4u||*sector>=STORE_SECTORS||*size==0||*size>4096u||
       *size>STORE_SECTORS*SECTOR_BYTES-*sector*SECTOR_BYTES)return LIB_DIRECTORY;
    return 0;
}

#ifndef TT_LIBRARIAN_INFO_CALL
static int32_t librarian_info(uint32_t index,uint32_t *record){typedef int32_t (*fn)(uint32_t,uint32_t *);int32_t result;
    result=((fn)(uintptr_t)0x14011219u)(index,record+2);if(result<0)return result;
    result=((fn)(uintptr_t)0x14011209u)(index,record+3);if(result<0)return result;
    return ((fn)(uintptr_t)0x14011189u)(index,record);}
#else
static int32_t librarian_info(uint32_t index,uint32_t *record){int32_t result;
    result=TT_LIBRARIAN_CHECKSUM_CALL(index,record+2);if(result<0)return result;
    result=TT_LIBRARIAN_SIZE_CALL(index,record+3);if(result<0)return result;
    return TT_LIBRARIAN_INFO_CALL(index,record);}
#endif

static uint32_t build_response(const uint8_t *request){
    uint32_t transaction=get32(request+8),operation=get32(request+12),index=get32(request+16);
    uint32_t offset=get32(request+20),wanted=get32(request+24),total=0,payload=0,object_offset=offset;int32_t result=0;
    uint8_t object[92];for(uint32_t i=0;i<sizeof(object);++i)object[i]=0;
    if(operation==LIB_INFO){
        uint32_t record[22];for(uint32_t i=0;i<22;++i)record[i]=0;
        result=librarian_info(index,record);
        if(result>=0){uint32_t name_length=record[4];if(name_length>68u){result=LIB_BAD_FRAME;}else{
            put32(object,0);for(uint32_t i=0;i<5;++i)put32(object+4+i*4,record[i]);
            copy(object+24,(const uint8_t *)(record+5),name_length);total=24u+name_length;}}
    }else if(operation==LIB_FILE_CHUNK){
        object_offset=0;
        uint32_t sector=0,size=0;result=preset_entry(index,&sector,&size);total=size;
        if(result>=0){if(wanted==0||wanted>LIB_MAX_CHUNK||offset>size||wanted>size-offset)result=LIB_BAD_FRAME;
            else{result=store_read(sector*SECTOR_BYTES+offset,object,wanted);if(result>=0){
                uint32_t after_sector=0,after_size=0;result=preset_entry(index,&after_sector,&after_size);
                if(result>=0&&(after_sector!=sector||after_size!=size))result=LIB_DIRECTORY;}}}
    }else result=LIB_BAD_FRAME;
    if(result>=0){if(wanted==0||wanted>LIB_MAX_CHUNK||offset>total||wanted>total-offset)result=LIB_BAD_FRAME;
        else payload=wanted;}
    uint8_t out[64];for(uint32_t i=0;i<sizeof(out);++i)out[i]=0;
    out[0]='L';out[1]='B';out[2]='R';out[3]='S';put32(out+4,1);put32(out+8,transaction);
    put32(out+12,(uint32_t)result);put32(out+16,total);put32(out+20,offset);put32(out+24,payload);
    if(payload)copy(out+28,object+object_offset,payload);
    put32(out+28+payload,crc32(out,28+payload));
    uint32_t length=32u+payload;copy((uint8_t *)runtime.response,out,length);runtime.response_length=length;return 0;
}

struct upload_port { const void *const *vtable; };
static int32_t upload_port_read(void *context,uint8_t *out,uint32_t length){(void)context;
    if(!out||!length||length>64u)return LIB_BAD_FRAME;
    uint32_t remaining=length;
    while(remaining){
        if(runtime.shutdown||runtime.upload_abort)return LIB_UPLOAD_ABORT;
        uint32_t saved=enter();uint32_t available=runtime.upload_length-runtime.upload_position;
        if(available){uint32_t n=available;if(n>remaining)n=remaining;
            copy(out,(const uint8_t *)runtime.upload_data+runtime.upload_position,n);
            runtime.upload_crc=tt_crc_update(runtime.upload_crc,(const uint8_t *)runtime.upload_data+runtime.upload_position,n);
            runtime.upload_position+=n;runtime.upload_consumed+=n;out+=n;remaining-=n;
            if(runtime.upload_position==runtime.upload_length){runtime.upload_position=0;runtime.upload_length=0;}
            barrier();leave(saved);
        }else{leave(saved);if(runtime.upload_consumed>=runtime.upload_total)return LIB_UPLOAD_SHORT;delay(1);}
    }
    return (int32_t)length;
}
static int32_t upload_port_write(void *context,const uint8_t *data,uint32_t length){(void)context;(void)data;(void)length;return LIB_BAD_FRAME;}
static const void *const upload_vtable[]={upload_port_read,upload_port_write};
static const struct upload_port upload_source={upload_vtable};

#ifndef TT_LIBRARIAN_UPLOAD_CALL
static int32_t librarian_upload(uint32_t index,uint32_t total){typedef int32_t (*fn)(uint32_t,void *,uint32_t);
    return ((fn)(uintptr_t)0x14011239u)(index,(void *)&upload_source,total);}
#else
static int32_t librarian_upload(uint32_t index,uint32_t total){return TT_LIBRARIAN_UPLOAD_CALL(index,(void *)&upload_source,total);}
#endif

#ifndef TT_LIBRARIAN_MOVE_CALL
static int32_t librarian_move(uint32_t source,uint32_t destination){typedef int32_t (*fn)(uint32_t,uint32_t);
    return ((fn)(uintptr_t)0x140110f9u)(source,destination);}
#else
static int32_t librarian_move(uint32_t source,uint32_t destination){return TT_LIBRARIAN_MOVE_CALL(source,destination);}
#endif
#ifndef TT_LIBRARIAN_ACTIVATE_CALL
static int32_t librarian_activate(uint32_t index){typedef int32_t (*fn)(uint32_t);
    return ((fn)(uintptr_t)0x140111b9u)(index);}
static uint32_t librarian_selection(void){return *(const volatile uint32_t *)(uintptr_t)0x100054d4u;}
#else
static int32_t librarian_activate(uint32_t index){return TT_LIBRARIAN_ACTIVATE_CALL(index);}
static uint32_t librarian_selection(void){return TT_LIBRARIAN_SELECTION();}
#endif

static void build_upload_response(void){int32_t result=librarian_upload(runtime.upload_index,runtime.upload_total);
    if(result>=0&&runtime.upload_consumed!=runtime.upload_total)result=LIB_UPLOAD_SHORT;
    uint32_t actual_crc=~runtime.upload_crc;
    if(result>=0&&actual_crc!=runtime.upload_expected_crc)result=LIB_UPLOAD_CRC;
    runtime.upload_result=(uint32_t)result;
    uint8_t out[24];for(uint32_t i=0;i<sizeof(out);++i)out[i]=0;
    out[0]='L';out[1]='B';out[2]='W';out[3]='U';put32(out+4,1);put32(out+8,runtime.upload_transaction);
    put32(out+12,(uint32_t)result);put32(out+16,runtime.upload_consumed);put32(out+20,actual_crc);
    copy((uint8_t *)runtime.response,out,sizeof(out));runtime.response_length=sizeof(out);barrier();
}

static void build_bank_response(const uint8_t *request){
    uint32_t transaction=get32(request+8),operation=get32(request+12),source=get32(request+16),destination=get32(request+20);
    int32_t result=operation==LIB_BANK_MOVE?librarian_move(source,destination):librarian_activate(source);
    uint8_t out[24];for(uint32_t i=0;i<sizeof(out);++i)out[i]=0;
    out[0]='L';out[1]='B';out[2]='W';out[3]='O';put32(out+4,1);put32(out+8,transaction);
    put32(out+12,operation);put32(out+16,(uint32_t)result);put32(out+20,librarian_selection());
    copy((uint8_t *)runtime.response,out,sizeof(out));runtime.response_length=sizeof(out);barrier();
}

static void worker_step(void){
    if(runtime.shutdown&&!runtime.pending&&!runtime.busy){runtime.retired=1;barrier();return;}
    if(!runtime.pending||runtime.busy)return;
    runtime.busy=1;runtime.pending=0;barrier();
    if(runtime.request[0]=='L'&&runtime.request[1]=='B'&&runtime.request[2]=='B'&&runtime.request[3]=='W')
        build_upload_response();
    else if(runtime.request[0]=='L'&&runtime.request[1]=='B'&&runtime.request[2]=='M'&&runtime.request[3]=='V')
        build_bank_response((const uint8_t *)runtime.request);
    else build_response((const uint8_t *)runtime.request);
    runtime.busy=0;barrier();
}

#ifndef MONITOR_HOST_TEST
static void worker(void *context){(void)context;for(;;){worker_step();if(runtime.retired)return;delay(1);}}
#endif

static uint32_t start_task(void){
    if(runtime.task_id)return 0;
    uint32_t saved=enter();int valid=stack_unowned();leave(saved);if(!valid)return 12;
#ifdef MONITOR_HOST_TEST
    runtime.task_id=1;return 0;
#else
    typedef int32_t (*create_fn)(void (*)(void *),uint32_t,uint8_t *,uint32_t,void *);
    int32_t task=((create_fn)(uintptr_t)0x10009329u)(worker,0x4au,(uint8_t *)(uintptr_t)LIB_STACK_BASE,
        LIB_STACK_BYTES,(void *)&runtime);if(task<0)return 16;runtime.task_id=(uint32_t)task;barrier();
    typedef int32_t (*start_fn)(uint32_t);return ((start_fn)(uintptr_t)0x1001684du)((uint32_t)task)<0?17u:0u;
#endif
}

static int task_retired(void){
#ifdef MONITOR_HOST_TEST
    return runtime.retired!=0;
#else
    if(!runtime.task_id)return runtime.retired!=0;
    if(runtime.task_id>=16)return 0;
    const volatile uint32_t *t=(const volatile uint32_t *)0x10007748u+runtime.task_id*11u;
    return (t[4]&5u)==5u;
#endif
}

__attribute__((section(".agent.entry"),used))
uint32_t tt_phase10_librarian(volatile struct tt_agent_mailbox *mailbox,uint32_t command,uint8_t *data,uint32_t *length){
    if(!mailbox||mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){if(!stack_unowned())return 13;clear_runtime();mailbox->state=2;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){if(runtime.task_id&&!task_retired())return 7;clear_runtime();mailbox->state=0;*length=0;return 0;}
    if(command==LIB_CAPABILITIES){if(!data||*length<20)return 3;data[0]='L';data[1]='B';data[2]='R';data[3]='1';
        put32(data+4,4);put32(data+8,100);put32(data+12,LIB_MAX_CHUNK);put32(data+16,31);*length=20;return 0;}
    if(command==LIB_PREPARE){if(!data||*length<12||runtime.shutdown)return 3;uint32_t status=start_task();
        data[0]='L';data[1]='B';data[2]='R';data[3]='W';put32(data+4,status);put32(data+8,runtime.task_id);*length=12;return 0;}
    if(command==LIB_SUBMIT){
        if(!data||*length!=32||data[0]!='L'||data[1]!='B'||data[2]!='R'||data[3]!='Q'||
           get32(data+4)!=1||get32(data+8)==0||get32(data+16)>=100||
           get32(data+24)>LIB_MAX_CHUNK||crc32(data,28)!=get32(data+28))return 3;
        uint32_t saved=enter();if(!runtime.task_id||runtime.pending||runtime.busy||runtime.shutdown){leave(saved);return 7;}
        runtime.response_length=0;copy((uint8_t *)runtime.request,data,32);runtime.pending=1;barrier();leave(saved);*length=0;return 0;
    }
    if(command==LIB_RESPONSE){uint32_t n=runtime.response_length;if(!data||!n||*length<n)return 3;
        copy(data,(const uint8_t *)runtime.response,n);*length=n;return 0;}
    if(command==LIB_UPLOAD_BEGIN){
        if(!data||*length!=24||data[0]!='L'||data[1]!='B'||data[2]!='B'||data[3]!='W'||get32(data+4)!=1||
           get32(data+8)==0||get32(data+12)>=100||get32(data+16)==0||get32(data+16)>LIB_MAX_PRESET)return 3;
        uint32_t saved=enter();if(!runtime.task_id||runtime.pending||runtime.busy||runtime.shutdown||runtime.upload_transaction){leave(saved);return 7;}
        runtime.response_length=0;copy((uint8_t *)runtime.request,data,24);runtime.upload_transaction=get32(data+8);
        runtime.upload_index=get32(data+12);runtime.upload_total=get32(data+16);runtime.upload_expected_crc=get32(data+20);
        runtime.upload_crc=0xffffffffu;runtime.upload_result=(uint32_t)LIB_UPLOAD_ABORT;runtime.pending=1;barrier();leave(saved);*length=0;return 0;
    }
    if(command==LIB_UPLOAD_CHUNK){
        if(!data||*length<25||*length>64||data[0]!='L'||data[1]!='B'||data[2]!='D'||data[3]!='C'||get32(data+4)!=1||
           get32(data+8)!=runtime.upload_transaction||get32(data+16)==0||get32(data+16)>LIB_UPLOAD_CHUNK_BYTES||
           *length!=24u+get32(data+16)||crc32(data,*length-4)!=get32(data+*length-4))return 3;
        uint32_t n=get32(data+16),saved=enter();
        if(!runtime.busy||runtime.upload_length||get32(data+12)!=runtime.upload_received||n>runtime.upload_total-runtime.upload_received){leave(saved);return 7;}
        copy((uint8_t *)runtime.upload_data,data+20,n);runtime.upload_length=n;runtime.upload_received+=n;barrier();leave(saved);*length=0;return 0;
    }
    if(command==LIB_UPLOAD_STATUS){if(!data||*length<40)return 3;data[0]='L';data[1]='B';data[2]='W';data[3]='S';
        put32(data+4,runtime.upload_transaction);put32(data+8,runtime.upload_index);put32(data+12,runtime.upload_total);
        put32(data+16,runtime.upload_received);put32(data+20,runtime.upload_consumed);put32(data+24,runtime.upload_length-runtime.upload_position);
        put32(data+28,runtime.busy);put32(data+32,runtime.response_length);put32(data+36,runtime.upload_result);*length=40;return 0;}
    if(command==LIB_UPLOAD_CLEAR){
        if(!data||*length!=12||data[0]!='L'||data[1]!='B'||data[2]!='W'||data[3]!='C'||get32(data+4)!=1||
           get32(data+8)!=runtime.upload_transaction||runtime.busy||runtime.pending||runtime.response_length!=24)return 3;
        uint32_t saved=enter();runtime.response_length=0;runtime.upload_transaction=0;runtime.upload_index=0;runtime.upload_total=0;
        runtime.upload_expected_crc=0;runtime.upload_crc=0;runtime.upload_received=0;runtime.upload_consumed=0;
        runtime.upload_length=0;runtime.upload_position=0;runtime.upload_result=0;runtime.upload_abort=0;barrier();leave(saved);*length=0;return 0;
    }
    if(command==LIB_UPLOAD_CANCEL){
        if(!data||*length!=12||data[0]!='L'||data[1]!='B'||data[2]!='W'||data[3]!='A'||get32(data+4)!=1||
           get32(data+8)!=runtime.upload_transaction||!runtime.busy)return 3;
        runtime.upload_abort=1;barrier();*length=0;return 0;
    }
    if(command==LIB_BANK_SUBMIT){
        if(!data||*length!=28||data[0]!='L'||data[1]!='B'||data[2]!='M'||data[3]!='V'||get32(data+4)!=1||
           get32(data+8)==0||get32(data+12)<LIB_BANK_MOVE||get32(data+12)>LIB_BANK_ACTIVATE||
           get32(data+16)>=100||(get32(data+12)==LIB_BANK_MOVE&&get32(data+20)>=100)||
           (get32(data+12)==LIB_BANK_ACTIVATE&&get32(data+20)!=0)||crc32(data,24)!=get32(data+24))return 3;
        uint32_t saved=enter();if(!runtime.task_id||runtime.pending||runtime.busy||runtime.shutdown||runtime.upload_transaction){leave(saved);return 7;}
        runtime.response_length=0;copy((uint8_t *)runtime.request,data,28);runtime.pending=1;barrier();leave(saved);*length=0;return 0;
    }
    if(command==LIB_SELECTION){if(!data||*length<12)return 3;uint32_t selection=librarian_selection();if(selection>=100)return 8;
        data[0]='L';data[1]='B';data[2]='S';data[3]='L';put32(data+4,1);put32(data+8,selection);*length=12;return 0;}
    if(command==LIB_STATUS){if(!data||*length<32)return 3;data[0]='L';data[1]='B';data[2]='R';data[3]='T';
        put32(data+4,runtime.pending);put32(data+8,runtime.busy);put32(data+12,runtime.response_length);
        put32(data+16,runtime.task_id);put32(data+20,runtime.shutdown);put32(data+24,runtime.retired);
        put32(data+28,(uint32_t)task_retired());*length=32;return 0;}
    if(command==LIB_RETIRE){if(!data||*length<8||runtime.pending||runtime.busy)return 3;runtime.shutdown=1;if(!runtime.task_id)runtime.retired=1;barrier();
        data[0]='L';data[1]='B';data[2]='R';data[3]='X';put32(data+4,runtime.task_id);*length=8;return 0;}
    return 2;
}
