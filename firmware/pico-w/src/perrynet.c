/* SPDX-License-Identifier: GPL-3.0-or-later
   Adapted from PerryNet protocol framing/command behavior; see provenance. */
#include "perrynet.h"
#include "version.h"
#include <string.h>
static network_bridge *link;
static uint32_t generation;
static uint8_t body[PN_PAYLOAD+8];
static size_t length;
static bool escaped,discard,active,ready;
#if !PICOTRON_RS232_ONLY
static bool uart_pending,uart_recovery;
static uint32_t uart_due,uart_confirm;
#endif
pn_settings pn_config;
uint16_t pn_u16(const uint8_t *p) { return (uint16_t)(p[0]|p[1]<<8); }
uint32_t pn_u32(const uint8_t *p) { return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24; }
void pn_put16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8); }
void pn_put32(uint8_t *p,uint32_t v) { for(unsigned i=0;i<4;++i)p[i]=(uint8_t)(v>>(8*i)); }
uint16_t pn_crc(const uint8_t *p,size_t n) {
    uint16_t crc=0xffff;
    while(n--) { crc^=(uint16_t)*p++<<8;for(unsigned i=0;i<8;++i)crc=(uint16_t)((crc<<1)^((crc&0x8000)?0x1021:0)); }
    return crc;
}
bool pn_output_ready(void) { return active && bridge_free(&link->from_net)>=PN_WIRE_MAX; }
bool pn_active(void) { return active; }
bool pn_send(uint8_t op,uint8_t seq,uint8_t channel,const uint8_t *payload,size_t n) {
    if(!active || n>PN_PAYLOAD)return false;
    /* Core 0 only, no callbacks/interrupts enter this encoder. */
    static uint8_t raw[PN_PAYLOAD+8],wire[PN_WIRE_MAX];
    raw[0]=1;raw[1]=op;raw[2]=seq;raw[3]=channel;pn_put16(raw+4,(uint16_t)n);
    if(n)memcpy(raw+6,payload,n);
    pn_put16(raw+6+n,pn_crc(raw,n+6));
    size_t w=0;wire[w++]=0xc0;
    for(size_t i=0;i<n+8;++i) {
        if(raw[i]==0xc0 || raw[i]==0xdb) { wire[w++]=0xdb;wire[w++]=raw[i]==0xc0?0xdc:0xdd; }
        else wire[w++]=raw[i];
    }
    wire[w++]=0xc0;return bridge_write(&link->from_net,wire,w);
}
bool pn_ack(uint8_t seq,uint8_t channel,uint8_t status,const uint8_t *data,size_t n) {
    uint8_t out[PN_PAYLOAD];
    if(n>=PN_PAYLOAD) {status=PN_BAD_LENGTH;n=0;}
    out[0]=status;if(n)memcpy(out+1,data,n);
    return pn_send(0x80,seq,channel,out,n+1);
}
bool pn_event(uint8_t channel,uint8_t event,const uint8_t *data,size_t n) {
    uint8_t out[PN_PAYLOAD];if(n>=PN_PAYLOAD)return false;
    out[0]=event;if(n)memcpy(out+1,data,n);
    return pn_send(0x81,0,channel,out,n+1);
}
void pn_settings_defaults(pn_settings *settings) {
    memset(settings,0,sizeof *settings);
    settings->baud=9600;settings->serial_baud=115200;settings->auto_join=true;
    settings->bridge_port=DEFAULT_BRIDGE_PORT;
}
bool pn_serial_baud_supported(uint32_t baud) {
    static const uint32_t rates[]={300,2400,9600,19200,31250,38400,57600,115200};
    for(unsigned i=0;i<sizeof rates/sizeof *rates;++i)if(baud==rates[i])return true;
    return false;
}
static void defaults(void) { pn_settings_defaults(&pn_config); }
#if !PICOTRON_RS232_ONLY
static bool uart_rate(uint32_t baud) {
    static const uint32_t rates[]={300,600,1200,2400,4800,9600,19200,38400,57600,115200};
    for(unsigned i=0;i<sizeof rates/sizeof *rates;++i)if(baud==rates[i])return true;
    return false;
}
#endif
static void dispatch(const pn_frame *f) {
    uint8_t out[64];
    switch(f->opcode) {
    case 0x70:pn_ack(f->seq,f->channel,PN_OK,f->payload,f->length);break;
    case 1: /* HELLO, protocol feature flags, not a hardware UART description. */
        out[0]=REV_D_VERSION_MAJOR;out[1]=REV_D_VERSION_MINOR;pn_put16(out+2,PN_PAYLOAD);
#if PICOTRON_RS232_ONLY
        /* Local discovery lets CPC terminals reach their RS232 menu. */
        out[4]=0;out[5]=0;pn_put32(out+6,0);
        static const char name[]="PICOTRON Pico RS232";
        memcpy(out+10,name,sizeof name);
        pn_ack(f->seq,f->channel,PN_OK,out,10+sizeof name);break;
    case 0x14: /* Wi-Fi status: radio off, disconnected, no addresses. */
        memset(out,0,28);pn_ack(f->seq,f->channel,PN_OK,out,28);break;
    default:pn_ack(f->seq,f->channel,PN_UNSUPPORTED,NULL,0);break;
#else
        out[4]=PN_CHANNELS;out[5]=PN_LISTENERS;
        pn_put32(out+6,0x7f);memcpy(out+10,"PerryNet Pico W",16);
        pn_ack(f->seq,f->channel,PN_OK,out,26);break;
    case 2:
        pn_ack(f->seq,f->channel,PN_OK,NULL,0);
        pn_net_reset();defaults();(void)pn_settings_load(&pn_config);pn_config.baud=9600;
        uart_pending=uart_recovery=false;ready=true;pn_net_init();break;
    case 0x10:
        out[0]=(uint8_t)strlen(pn_config.ssid);out[1]=pn_config.password[0]!=0;
        memcpy(out+2,pn_config.ssid,out[0]);pn_ack(f->seq,f->channel,PN_OK,out,out[0]+2u);break;
    case 0x11:
        if(f->length<2 || f->payload[0]>32 || f->payload[1]>64 || f->length!=2u+f->payload[0]+f->payload[1]) {
            pn_ack(f->seq,f->channel,PN_BAD_LENGTH,NULL,0);break;
        }
        /* Embedded NUL would silently change the configured network/key. */
        if(memchr(f->payload+2,0,f->length-2)) {pn_ack(f->seq,f->channel,PN_BAD_ARGUMENT,NULL,0);break;}
        memset(pn_config.ssid,0,sizeof pn_config.ssid);memset(pn_config.password,0,sizeof pn_config.password);
        memcpy(pn_config.ssid,f->payload+2,f->payload[0]);
        memcpy(pn_config.password,f->payload+2+f->payload[0],f->payload[1]);
        pn_ack(f->seq,f->channel,PN_OK,NULL,0);break;
    case 0x15:pn_ack(f->seq,f->channel,pn_settings_save(&pn_config),NULL,0);break;
    case 0x50:
        pn_put32(out,pn_config.baud);out[4]=0;pn_ack(f->seq,f->channel,PN_OK,out,5);break;
    case 0x51:
        if(f->length!=5) {pn_ack(f->seq,f->channel,PN_BAD_LENGTH,NULL,0);break;}
        if(!uart_rate(pn_u32(f->payload)) || (f->payload[4]&~3u)) {pn_ack(f->seq,f->channel,PN_BAD_ARGUMENT,NULL,0);break;}
        if(f->payload[4]&1) {pn_ack(f->seq,f->channel,PN_UNSUPPORTED,NULL,0);break;}
        {
            pn_settings proposed=pn_config;proposed.baud=pn_u32(f->payload);
            uint8_t status=(f->payload[4]&2)?pn_settings_save(&proposed):PN_OK;
            pn_ack(f->seq,f->channel,status,NULL,0);
            if(status!=PN_OK)break;
            pn_config.baud=proposed.baud;uart_pending=true;uart_due=pn_millis()+100;
            uart_recovery=!(f->payload[4]&2) && pn_config.baud!=9600;
        }break;
    default:pn_net_command(f);break;
#endif
    }
}
static void frame(void) {
    if(length<8) {pn_ack(0,0,PN_BAD_FRAME,NULL,0);return;}
    unsigned n=pn_u16(body+4);
    if(n>PN_PAYLOAD || length!=n+8) {pn_ack(body[2],body[3],PN_BAD_LENGTH,NULL,0);return;}
    if(body[0]!=1 || pn_crc(body,n+6)!=pn_u16(body+n+6)) {pn_ack(body[2],body[3],PN_BAD_FRAME,NULL,0);return;}
    pn_frame f={body[1],body[2],body[3],(uint16_t)n,body+6};
#if !PICOTRON_RS232_ONLY
    if(uart_recovery && !uart_pending)uart_recovery=false;
#endif
    dispatch(&f);
}
void pn_init(network_bridge *bridge) {
    /* Force a first handshake even when core 1 already selected Wi-Fi at boot. */
    link=bridge;generation=~bridge_load(&link->request);active=false;ready=false;
    defaults();(void)pn_settings_load(&pn_config);
#if !PICOTRON_RS232_ONLY
    pn_config.baud=9600;pn_net_init();
#endif
}
void pn_poll(void) {
    uint32_t requested=bridge_load(&link->request);
    if(requested!=generation) {
        active=false;
#if !PICOTRON_RS232_ONLY
        pn_net_reset();uart_pending=uart_recovery=false;
#endif
        bridge_clear(&link->to_net);bridge_clear(&link->from_net);
        length=0;escaped=discard=false;
        generation=requested;active=(requested&1)!=0;ready=active;
        bridge_store(&link->acknowledge,requested);
    }
    if(active && ready && pn_output_ready()) {ready=!pn_event(0,1,NULL,0);}
#if !PICOTRON_RS232_ONLY
    pn_net_poll(active);
#endif
    if(!active)return;
#if !PICOTRON_RS232_ONLY
    uint32_t now=pn_millis();
    if(uart_pending && (int32_t)(now-uart_due)>=0) {uart_pending=false;uart_confirm=now;}
    if(uart_recovery && !uart_pending && (uint32_t)(now-uart_confirm)>=5000) {
        pn_config.baud=9600;uart_recovery=false;length=0;escaped=discard=false;ready=true;
    }
#endif
    uint8_t value;
    /* Bounded work per USB/poll pass; stop before consuming a frame if no
       worst-case ACK fits. Every emitted frame is published atomically. */
    for(unsigned i=0;i<256 && pn_output_ready() && bridge_read(&link->to_net,&value);++i) {
        if(value==0xc0) {
            if(escaped && !discard)pn_ack(0,0,PN_BAD_FRAME,NULL,0);
            else if(length && !discard)frame();
            length=0;escaped=discard=false;continue;
        }
        if(discard)continue;
        if(escaped) {
            escaped=false;
            if(value==0xdc)value=0xc0;
            else if(value==0xdd)value=0xdb;
            else {pn_ack(0,0,PN_BAD_FRAME,NULL,0);discard=true;length=0;continue;}
        }else if(value==0xdb) {escaped=true;continue;}
        if(length==sizeof body) {pn_ack(0,0,PN_BAD_LENGTH,NULL,0);length=0;discard=true;continue;}
        body[length++]=value;
    }
}
