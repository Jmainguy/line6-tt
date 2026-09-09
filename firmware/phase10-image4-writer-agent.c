#include <stdint.h>
#include "tt-agent-abi.h"
#include "tt-crc32.h"

/* Volatile, image-4-only SD transaction.  The two admitted payload CRCs are
 * pinned stock 2.61 and the PBEN-query candidate.  No sector is host chosen. */
enum { CMD_INFO=0x400u,CMD_STATUS=0x401u,CMD_BEGIN=0x402u,CMD_WRITE=0x403u,
       CMD_VERIFY=0x404u,CMD_COMMIT=0x405u,CMD_ABORT=0x406u,
       CMD_READ_BASE=0x5000u };
enum { ACTIVE_SECTOR=0x29000u,STAGE_SECTOR=0x50000u,SECTOR_BYTES=512u,
       PAYLOAD_SIZE=169672u,TOTAL_SIZE=PAYLOAD_SIZE+512u,CHUNK_BYTES=56u,
       SLOT_MAGIC=0x56112603u,VERSION_261=0x02610000u,
       STOCK_CRC=0x62a43bbeu,CANDIDATE_CRC=0x364033d3u,
       VERIFY_WORD=0x34465256u,COMMIT_WORD=0x344d4f43u,ABORT_WORD=0x34544241u }; /* VRF4, COM4, ABT4 */
enum { IDLE=0,RECEIVING=1,VERIFIED=2,COMMITTED=3 };
enum { E_FRAME=1,E_STATE=2,E_READ=3,E_WRITE=4,E_ACTIVE=5,E_SEQUENCE=6,
       E_CRC=7,E_IDENTITY=8 };

struct state { uint32_t magic,state,error,total,next_offset,expected_crc,observed_crc,sectors;
    uint8_t sector[SECTOR_BYTES]; };
__attribute__((section(".agent.runtime"))) static volatile struct state s={.magic=0x31573449u}; /* I4W1 */

static uint32_t get32(const uint8_t *p){return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static void copy(uint8_t *d,const uint8_t *p,uint32_t n){while(n--)*d++=*p++;}
static void clear_sector(void){for(uint32_t i=0;i<SECTOR_BYTES;++i)s.sector[i]=0;}
#ifndef MONITOR_HOST_TEST
typedef int32_t (*sd_fn)(void *,uint32_t,uint32_t);
static int32_t rd(uint32_t n){return ((sd_fn)(uintptr_t)0x1000d09du)((void *)s.sector,n,1);}
static int32_t wr(uint32_t n){return ((sd_fn)(uintptr_t)0x1000d185u)((void *)s.sector,n,1);}
#else
static int32_t rd(uint32_t n){return TT_I4_READ((uint8_t *)s.sector,n);}
static int32_t wr(uint32_t n){return TT_I4_WRITE((const uint8_t *)s.sector,n);}
#endif
static int read_sector(uint32_t n){if(rd(n)<0){s.error=E_READ;return -1;}return 0;}
static int write_sector(uint32_t n){if(wr(n)<0){s.error=E_WRITE;return -1;}return 0;}
static int admitted_crc(uint32_t v){return v==STOCK_CRC||v==CANDIDATE_CRC;}
static int valid_header(const uint8_t *p){return get32(p)==SLOT_MAGIC&&get32(p+4)==VERSION_261&&
    admitted_crc(get32(p+8))&&get32(p+12)==PAYLOAD_SIZE;}
static void reset(void){s.state=IDLE;s.error=0;s.total=0;s.next_offset=0;s.expected_crc=0;s.observed_crc=0;s.sectors=0;clear_sector();}
static uint32_t crc_stage(void){uint32_t crc=0xffffffffu,remaining=PAYLOAD_SIZE;
    for(uint32_t n=1;n<(TOTAL_SIZE+511u)/512u;++n){if(read_sector(STAGE_SECTOR+n)<0)return 0;
        uint32_t take=remaining>512u?512u:remaining;crc=tt_crc_update(crc,(const uint8_t *)s.sector,take);remaining-=take;}
    return ~crc;}
static void status(uint8_t *d,uint32_t *length){put32(d,s.magic);put32(d+4,s.state);put32(d+8,s.error);put32(d+12,s.total);
    put32(d+16,s.next_offset);put32(d+20,s.expected_crc);put32(d+24,s.observed_crc);put32(d+28,ACTIVE_SECTOR);put32(d+32,STAGE_SECTOR);*length=36;}

__attribute__((section(".agent.entry"),used))
uint32_t tt_phase10_image4_writer(volatile struct tt_agent_mailbox *mailbox,uint32_t command,uint8_t *data,uint32_t *length){
    if(!mailbox||mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||mailbox->abi_version!=1||!length)return E_FRAME;
    if(command==TT_AGENT_CMD_START){reset();mailbox->state=2;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){if(s.state==RECEIVING)return E_STATE;reset();mailbox->state=0;*length=0;return 0;}
    if(command==CMD_INFO){if(!data||*length<32)return E_FRAME;data[0]='I';data[1]='4';data[2]='W';data[3]='1';put32(data+4,1);
        put32(data+8,ACTIVE_SECTOR);put32(data+12,STAGE_SECTOR);put32(data+16,PAYLOAD_SIZE);put32(data+20,STOCK_CRC);put32(data+24,CANDIDATE_CRC);put32(data+28,CHUNK_BYTES);*length=32;return 0;}
    if(command==CMD_STATUS){if(!data||*length<36)return E_FRAME;status(data,length);return 0;}
    if(command>=CMD_READ_BASE&&command<CMD_READ_BASE+(TOTAL_SIZE+63u)/64u){if(!data||*length>64u)return E_FRAME;
        uint32_t off=(command-CMD_READ_BASE)*64u,n=*length;if(off+n>TOTAL_SIZE)n=TOTAL_SIZE-off;
        uint32_t sec=off/512u,within=off%512u;if(within+n>512u)return E_FRAME;if(read_sector(ACTIVE_SECTOR+sec)<0)return s.error;
        copy(data,(const uint8_t *)s.sector+within,n);*length=n;return 0;}
    if(command==CMD_ABORT){if(!data||*length!=4||get32(data)!=ABORT_WORD)return E_FRAME;reset();*length=0;return 0;}
    if(command==CMD_BEGIN){if(!data||*length!=12||get32(data)!=TOTAL_SIZE||!admitted_crc(get32(data+4)))return E_FRAME;
        reset();if(read_sector(ACTIVE_SECTOR)<0)return s.error;if(!valid_header((const uint8_t *)s.sector)||get32(data+8)!=get32((const uint8_t *)s.sector+8)){s.error=E_ACTIVE;return s.error;}
        s.total=TOTAL_SIZE;s.expected_crc=get32(data+4);s.sectors=(TOTAL_SIZE+511u)/512u;s.state=RECEIVING;clear_sector();*length=0;return 0;}
    if(command==CMD_WRITE){if(!data||*length<9||*length>64||s.state!=RECEIVING)return E_FRAME;
        uint32_t off=get32(data),n=get32(data+4);if(n==0||n>CHUNK_BYTES||*length!=8u+n||off!=s.next_offset||off+n>TOTAL_SIZE){s.error=E_SEQUENCE;return s.error;}
        uint32_t pos=0;while(pos<n){uint32_t within=(off+pos)%512u,take=512u-within;if(take>n-pos)take=n-pos;
            copy((uint8_t *)s.sector+within,data+8+pos,take);pos+=take;if(within+take==512u||off+pos==TOTAL_SIZE){if(write_sector(STAGE_SECTOR+(off+pos-1u)/512u)<0)return s.error;clear_sector();}}
        s.next_offset=off+n;*length=0;return 0;}
    if(command==CMD_VERIFY){if(!data||*length!=4||get32(data)!=VERIFY_WORD)return E_FRAME;
        if(s.state!=RECEIVING||s.next_offset!=TOTAL_SIZE)return E_STATE;
        if(read_sector(STAGE_SECTOR)<0)return s.error;
        if(!valid_header((const uint8_t *)s.sector)||get32((const uint8_t *)s.sector+8)!=s.expected_crc){s.error=E_IDENTITY;return s.error;}
        s.observed_crc=crc_stage();if(s.error)return s.error;if(s.observed_crc!=s.expected_crc){s.error=E_CRC;return s.error;}s.state=VERIFIED;*length=0;return 0;}
    if(command==CMD_COMMIT){if(!data||*length!=4||get32(data)!=COMMIT_WORD||s.state!=VERIFIED)return E_STATE;
        for(uint32_t n=1;n<s.sectors;++n){if(read_sector(STAGE_SECTOR+n)<0||write_sector(ACTIVE_SECTOR+n)<0)return s.error;}
        if(read_sector(STAGE_SECTOR)<0||write_sector(ACTIVE_SECTOR)<0)return s.error;
        s.state=COMMITTED;*length=0;return 0;}
    return 2;
}
