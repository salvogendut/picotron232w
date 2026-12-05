/* 1984 test backend: real Revision D register/framing code, deterministic
   network callbacks. No RF, live DNS/TCP stack or PIO timing is simulated. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "usifac.h"
#include "protocol.h"
#include "perrynet.h"
static protocol board;
static network_bridge bridge;
static uint32_t epoch,ms;
static int linked,opened,pulls;
static const char *scenario;
static uint32_t baud_started,release_keys;
static unsigned uart_written,uart_ack_left,uart_received;
static bool uart_ready,exit_sent;
/* Linker wrapper adds SHIFT+ESC to the matrix read during the serial test.
   An opaque keyboard pointer avoids depending on optional SDL headers. */
extern u8 __real_kbd_read_row(void *keyboard,u8 row);
u8 __wrap_kbd_read_row(void *keyboard,u8 row) {
    u8 value=__real_kbd_read_row(keyboard,row);
    if(release_keys) {
        if(row==2)value&=(u8)~(1u<<5);
        if(row==8)value&=(u8)~(1u<<2);
    }
    return value;
}
uint32_t pn_millis(void) {return ms;}
bool pn_settings_load(pn_settings *s) {strcpy(s->ssid,"test-ap");return true;}
uint8_t pn_settings_save(const pn_settings *s) {(void)s;return PN_OK;}
void pn_net_init(void) {linked=strcmp(scenario,"retry")!=0 && strcmp(scenario,"serial-offline")!=0;}
void pn_net_reset(void) {opened=pulls=0;}
void pn_net_poll(bool active) {(void)active;}
void pn_net_command(const pn_frame *f) {
    uint8_t out[256]={0};size_t n=0;uint8_t status=0;
    switch(f->opcode) {
    case 0x14:
        out[0]=linked?3:4;out[1]=linked;
        if(linked) {out[6]=192;out[8]=2;out[9]=20;}
        n=28;break;
    case 0x12:linked=1;fprintf(stderr,"PICO4_TEST WIFI_JOIN\n");break;
    case 0x30:
        assert(f->length==f->payload[0]+4u);
        assert(f->payload[f->length-1]==3);
        if(!strcmp(scenario,"connect-fail"))status=PN_CONNECT_FAILED;
        else {opened=1;out[0]=1;out[1]=192;out[3]=2;out[4]=20;n=7;}
        fprintf(stderr,"PICO4_TEST OPEN\n");break;
    case 0x35:
        assert(opened && f->channel==1);
        assert(f->length==2 && pn_u16(f->payload)==256);
        if(pulls++==0) {
            const uint8_t greeting[]={27,'[','2','J','H','e','l','l','o',13,10,255,253,31,255,253,24,255,250,24,1,255,240};
            memcpy(out,greeting,sizeof greeting);
            memset(out+sizeof greeting,'x',sizeof out-sizeof greeting);n=sizeof out;
            fprintf(stderr,"PICO4_TEST PULL_256\n");
        }else if(pulls==30) {pn_event(1,0x11,NULL,0);fprintf(stderr,"PICO4_TEST REMOTE_CLOSE\n");}
        break;
    case 0x32:
        assert(opened && f->channel==1);
        if(f->length>=3 && f->payload[0]==255)fprintf(stderr,"PICO4_TEST TELNET %u %u\n",f->payload[1],f->payload[2]);
        pn_put16(out,f->length);n=2;break;
    default:status=PN_BAD_OPCODE;
    }
    pn_ack(f->seq,f->channel,status,out,n);
}
void usifac_init(USIfAC *u,bool enable,const char *backend,int port,const char *path) {
    (void)backend;(void)port;(void)path;memset(u,0,sizeof *u);u->present=enable;
    u->pty_master=u->tcp_listen=u->tcp_client=-1;
    scenario=getenv("PICO4_SCENARIO");if(!scenario)scenario="connected";
    protocol_init(&board);pn_init(&bridge);
}
void usifac_shutdown(USIfAC *u) {(void)u;}
void usifac_attach_perryfi(USIfAC *u,struct Perryfi *p) {(void)u;(void)p;}
void usifac_poll(USIfAC *u) {
    if(!u->present || !strcmp(scenario,"absent"))return;
    ms+=20;
    /* Test-only matrix injection to exercise real KM_TEST_KEY/SHIFT+ESC.
       PTY paste supports printable characters but no modifier combinations. */
    if(release_keys && ms>=release_keys)release_keys=0;
    if(epoch!=board.route_epoch) {epoch=board.route_epoch;bridge_store(&bridge.request,(epoch<<1)|board.wifi);}
    pn_poll();
    uint8_t b;
    if(!board.wifi) {
        if(board.pending_baud) {
            if(!baud_started)baud_started=ms;
            if(ms-baud_started>=60) {
                uint32_t baud=board.pending_baud;
                if(!strcmp(scenario,"serial-fail"))board.baud_reply=false;
                protocol_baud_applied(&board,baud,baud);
                uart_ack_left=(unsigned)queue_count(&board.rx);
                uart_ready=true;
                fprintf(stderr,"PICO4_TEST UART_BAUD %u\n",(unsigned)baud);
                if(strcmp(scenario,"serial-fail")) {
                    const uint8_t greeting[]={27,'[','2','J','R','S','2','3','2',' ',255,251,253,192,219,13,10};
                    for(size_t i=0;i<sizeof greeting;++i)protocol_receive(&board,greeting[i]);
                }
            }
            return;
        }
        while(queue_get(&board.tx,&b)) {
            assert(uart_ready);
            fprintf(stderr,"PICO4_TEST UART_TX %02X\n",b);++uart_written;
            protocol_receive(&board,b); /* controlled serial peer echo */
        }
        unsigned expected=!strcmp(scenario,"serial-fast")?4:3;
        if(!exit_sent && uart_written==expected && uart_received>=17+expected) {
            release_keys=ms+80;exit_sent=true;
            fprintf(stderr,"PICO4_TEST UART_ESCAPE\n");
        }
        return;
    }
    while(queue_get(&board.tx,&b)) {assert(bridge_write(&bridge.to_net,&b,1));pn_poll();}
    while(queue_count(&board.rx)<QUEUE_SIZE && bridge_read(&bridge.from_net,&b))protocol_receive(&board,b);
}
u8 usifac_read(USIfAC *u,u8 lo) {
    if(!u->present || !strcmp(scenario,"absent"))return 255;
    uint8_t b=protocol_read(&board,lo&1);
    if(!(lo&1) && !board.wifi && queue_count(&board.rx) && uart_ready) {
        if(uart_ack_left)--uart_ack_left;
        else {++uart_received;fprintf(stderr,"PICO4_TEST UART_RX %02X\n",b);}
    }
    protocol_read_commit(&board,lo&1);return b;
}
void usifac_write(USIfAC *u,u8 lo,u8 value) {
    if(!u->present || !strcmp(scenario,"absent"))return;
    if(lo&1)fprintf(stderr,"PICO4_TEST CONTROL %u\n",value);
    protocol_write(&board,lo&1,value);
}
