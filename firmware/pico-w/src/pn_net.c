/* SPDX-License-Identifier: GPL-3.0-or-later
 * PerryNet v1 over the lwIP raw API. All functions/callbacks run on core 0.
 * Socket input is bounded; TCP receive windows advance only after host delivery.
 */
#include "perrynet.h"
#include "wifi_diag.h"
#include "tcp_serial.h"
#include "pico/stdlib.h"
#include "pico/cyw43_arch.h"
#include "lwip/dns.h"
#include "lwip/tcp.h"
#include "lwip/udp.h"
#include <string.h>
#define RX_SIZE 2048u
#define UDP_SIZE 256u

typedef struct {
    unsigned type; /* 0 free, 1 TCP, 2 UDP */
    struct tcp_pcb *tcp;
    struct udp_pcb *udp;
    uint8_t rx[RX_SIZE];
    unsigned head,tail;
    bool pull,closed,error,opening,accepted,datagram,udp_error;
    uint8_t listener,peer[4];
    uint16_t peer_port,udp_length;
    uint32_t next_push;
} channel;
static channel channels[PN_CHANNELS];
static struct tcp_pcb *listeners[PN_LISTENERS];
static uintptr_t token;
static struct {
    bool busy,done,tcp;
    uint8_t seq,channel,flags,status;
    int slot;
    uint16_t port;
    uint32_t since;
    uint8_t result[7];
    unsigned length;
} pending;
static bool was_up,up_event,down_event;
static uint32_t attempts,ups,downs,attempt_at,up_at,down_at;
static uint32_t utc,utc_at,ntp_due,ntp_started;
static struct udp_pcb *ntp;
static ip_addr_t ntp_ip;
static uint8_t ntp_cookie[8];
static uintptr_t ntp_token;
static bool ntp_dns;

uint32_t pn_millis(void) { return to_ms_since_boot(get_absolute_time()); }
static bool online(void) { return wifi_diag_link()==CYW43_LINK_UP; }
static void ip_bytes(uint8_t *out,const ip_addr_t *ip) { memcpy(out,&ip_2_ip4(ip)->addr,4); }
static void ip_from(ip_addr_t *ip,const uint8_t *in) { IP_ADDR4(ip,in[0],in[1],in[2],in[3]); }
static int free_slot(void) {
    for(unsigned i=0;i<PN_CHANNELS;++i)if(!channels[i].type)return (int)i;
    return -1;
}
static channel *get(uint8_t id,unsigned type) {
    return id && id<=PN_CHANNELS && channels[id-1].type==type ? &channels[id-1] : NULL;
}
static void close_channel(channel *c) {
    if(c->tcp) {
        tcp_arg(c->tcp,NULL);tcp_recv(c->tcp,NULL);tcp_err(c->tcp,NULL);
        if(tcp_close(c->tcp)!=ERR_OK)tcp_abort(c->tcp);
    }
    if(c->udp)udp_remove(c->udp);
    memset(c,0,sizeof *c);
}
static void close_objects(void) {
    ++token;pending.busy=false;
    for(unsigned i=0;i<PN_CHANNELS;++i)close_channel(&channels[i]);
    for(unsigned i=0;i<PN_LISTENERS;++i)if(listeners[i]) {
        tcp_arg(listeners[i],NULL);tcp_accept(listeners[i],NULL);
        (void)tcp_close(listeners[i]);listeners[i]=NULL;
    }
}
void pn_net_reset(void) { close_objects();up_event=online();down_event=false; }
static void stop_ntp(void) {
    ++ntp_token;ntp_dns=false;
    if(ntp)udp_remove(ntp);
    ntp=NULL;
}
void wifi_network_closing(void) {
    tcp_serial_network_down();
    bool reply=pending.busy;
    uint8_t seq=pending.seq,ch=pending.channel;
    close_objects();stop_ntp();
    if(reply) {pending.busy=pending.done=true;pending.seq=seq;pending.channel=ch;
        pending.status=PN_WIFI_DOWN;pending.length=0;}
}
uint8_t pn_net_join(const char *ssid,const char *password) {
    if(!ssid[0])return PN_BAD_ARGUMENT;
    ++attempts;attempt_at=pn_millis();
    int result=wifi_diag_join(ssid,password);
    return result || wifi_diag_link()<0 ? PN_CONNECT_FAILED : PN_OK;
}
void pn_net_init(void) {
    wifi_diag_disconnect();
    was_up=up_event=down_event=false;
    if(pn_config.auto_join && pn_config.ssid[0])(void)pn_net_join(pn_config.ssid,pn_config.password);
}
void pn_bridge_poll(bool allow_auto_join) {
    if (!bridge_status.enabled) return;
    uint32_t now = pn_millis();
    /* wifi_diag owns association/DHCP timeouts. Retry saved credentials only
       once the driver has powered down, at most once per ten seconds. */
    if (allow_auto_join && pn_config.auto_join && pn_config.ssid[0] &&
        !wifi_diag_radio() && (!attempts || (uint32_t)(now - attempt_at) >= 10000))
        pn_net_join(pn_config.ssid, pn_config.password);
    tcp_serial_poll(online(), now);
}
static uint8_t wifi_status(void) {
    int state=wifi_diag_link();
    if(state==CYW43_LINK_UP)return 3; /* Arduino WL_CONNECTED */
    if(state==CYW43_LINK_NONET)return 1;
    if(state<0)return 4;
    return wifi_diag_radio()?0:6;
}
void pn_net_status(uint8_t out[28]) {
    memset(out,0,28);out[0]=wifi_status();out[1]=online();
    if(!wifi_diag_radio())return;
    int32_t rssi=0;(void)cyw43_wifi_get_rssi(&cyw43_state,&rssi);
    pn_put32(out+2,(uint32_t)rssi);
    const struct netif *n=&cyw43_state.netif[CYW43_ITF_STA];
    memcpy(out+6,&netif_ip4_addr(n)->addr,4);memcpy(out+10,&netif_ip4_gw(n)->addr,4);
    memcpy(out+14,&netif_ip4_netmask(n)->addr,4);ip_bytes(out+18,dns_getserver(0));
    memcpy(out+22,n->hwaddr,6);
}
static void diagnostics(uint8_t *out) {
    uint8_t net[28];pn_net_status(net);memset(out,0,77);
    out[0]=net[0];out[1]=net[1];out[2]=wifi_diag_radio()?1:0;
    /* ESP PHY/sleep/channel/reason fields have no equivalent exposed here. */
    memcpy(out+6,net+2,26);
    if(wifi_diag_radio())(void)cyw43_wifi_get_bssid(&cyw43_state,out+32);
    pn_put32(out+40,attempts);pn_put32(out+44,ups);pn_put32(out+48,downs);
    pn_put32(out+52,ups);
    uint32_t now=pn_millis();pn_put32(out+60,now-attempt_at);
    pn_put32(out+64,ups?now-up_at:0);pn_put32(out+68,downs?now-down_at:0);
    pn_put32(out+72,ups?now-up_at:0);
}
static void pending_fail(uint8_t status) {
    if(pending.tcp && pending.slot>=0)close_channel(&channels[pending.slot]);
    pending.status=status;pending.length=0;pending.done=true;++token;
}
static err_t received(void *arg,struct tcp_pcb *pcb,struct pbuf *p,err_t error) {
    (void)pcb;channel *c=arg;
    if(!p) {c->closed=true;return ERR_OK;}
    if(error!=ERR_OK)return error;
    if(p->tot_len>RX_SIZE-(c->head-c->tail))return ERR_MEM;
    for(struct pbuf *part=p;part;part=part->next) {
        const uint8_t *data=part->payload;
        for(unsigned i=0;i<part->len;++i)c->rx[c->head++&(RX_SIZE-1)]=data[i];
    }
    pbuf_free(p);return ERR_OK;
}
static void tcp_error(void *arg,err_t error) {
    (void)error;channel *c=arg;c->tcp=NULL;c->closed=c->error=true;
    if(c->opening && pending.busy && &channels[pending.slot]==c)pending_fail(PN_CONNECT_FAILED);
}
static void attach(channel *c,struct tcp_pcb *pcb) {
    c->type=1;c->tcp=pcb;c->next_push=pn_millis()+120;
    tcp_arg(pcb,c);tcp_recv(pcb,received);tcp_err(pcb,tcp_error);
}
static err_t connected(void *arg,struct tcp_pcb *pcb,err_t error) {
    channel *c=arg;
    if(error!=ERR_OK) {pending_fail(PN_CONNECT_FAILED);return ERR_OK;}
    c->opening=false;
    pending.result[0]=(uint8_t)(c-channels+1);
    ip_bytes(pending.result+1,&pcb->local_ip);pn_put16(pending.result+5,pcb->local_port);
    pending.status=PN_OK;pending.length=7;pending.done=true;return ERR_OK;
}
static void resolved(const char *name,const ip_addr_t *ip,void *arg) {
    (void)name;
    if((uintptr_t)arg!=token || !pending.busy || pending.done)return;
    if(!ip) {pending_fail(PN_CONNECT_FAILED);return;}
    if(!pending.tcp) {
        ip_bytes(pending.result,ip);pending.length=4;pending.status=PN_OK;pending.done=true;return;
    }
    channel *c=&channels[pending.slot];struct tcp_pcb *pcb=tcp_new();
    if(!pcb) {pending_fail(PN_NO_SLOT);return;}
    attach(c,pcb);c->opening=true;c->pull=(pending.flags&2)!=0;
    if(pending.flags&1)tcp_nagle_disable(pcb);
    if(tcp_connect(pcb,ip,pending.port,connected)!=ERR_OK)pending_fail(PN_CONNECT_FAILED);
}
static err_t accepted(void *arg,struct tcp_pcb *pcb,err_t error) {
    if(error!=ERR_OK || !pcb)return ERR_VAL;
    int slot=free_slot();
    if(slot<0 || !pn_active()) {tcp_abort(pcb);return ERR_ABRT;}
    channel *c=&channels[slot];attach(c,pcb);tcp_nagle_disable(pcb);
    c->accepted=true;c->listener=(uint8_t)(uintptr_t)arg;
    ip_bytes(c->peer,&pcb->remote_ip);c->peer_port=pcb->remote_port;
    return ERR_OK;
}
static unsigned peek(channel *c,uint8_t *out,unsigned n) {
    if(n>c->head-c->tail)n=c->head-c->tail;
    for(unsigned i=0;i<n;++i)out[i]=c->rx[(c->tail+i)&(RX_SIZE-1)];
    return n;
}
static void consume(channel *c,unsigned n) { c->tail+=n;if(c->tcp && n)tcp_recved(c->tcp,(u16_t)n); }
static void udp_received(void *arg,struct udp_pcb *pcb,struct pbuf *p,const ip_addr_t *ip,u16_t port) {
    (void)pcb;channel *c=arg;
    if(!p)return;
    if(c->datagram)c->udp_error=true;
    else {
        c->udp_length=p->tot_len>UDP_SIZE?UDP_SIZE:p->tot_len;
        pbuf_copy_partial(p,c->rx,c->udp_length,0);ip_bytes(c->peer,ip);
        c->peer_port=port;c->datagram=true;
    }
    pbuf_free(p);
}
static uint8_t datagram_send(struct udp_pcb *pcb,const ip_addr_t *ip,uint16_t port,const uint8_t *data,unsigned n) {
    struct pbuf *p=pbuf_alloc(PBUF_TRANSPORT,(u16_t)n,PBUF_RAM);
    if(!p)return PN_IO_ERROR;
    err_t e=pbuf_take(p,data,(u16_t)n);
    if(e==ERR_OK)e=udp_sendto(pcb,p,ip,port);
    pbuf_free(p);return e==ERR_OK?PN_OK:PN_IO_ERROR;
}
/* One NTP request per minute until synchronized, then hourly. Validate source,
   server mode/stratum and the echoed originate cookie before accepting UTC. */
static void ntp_received(void *arg,struct udp_pcb *pcb,struct pbuf *p,const ip_addr_t *ip,u16_t port) {
    (void)arg;(void)pcb;uint8_t b[48];
    if(p && p->tot_len>=48 && port==123 && ip_addr_cmp(ip,&ntp_ip)) {
        pbuf_copy_partial(p,b,sizeof b,0);
        if((b[0]&7)==4 && (b[0]>>6)!=3 && b[1]>0 && b[1]<16 && !memcmp(b+24,ntp_cookie,8)) {
            uint32_t secs=(uint32_t)b[40]<<24|(uint32_t)b[41]<<16|(uint32_t)b[42]<<8|b[43];
            /* NTP era rollover in 2036 wraps subtraction into valid Unix time. */
            uint32_t unix_time=secs-2208988800u;
            if(unix_time>=1704067200u) {utc=unix_time;utc_at=pn_millis();ntp_due=utc_at+3600000;}
        }
    }
    if(p)pbuf_free(p);
}
static void ntp_resolved(const char *name,const ip_addr_t *ip,void *arg) {
    (void)name;
    if((uintptr_t)arg!=ntp_token || !ntp_dns)return;
    ntp_dns=false;if(!ip || !online())return;
    ntp=udp_new();if(!ntp)return;
    if(udp_bind(ntp,IP_ADDR_ANY,0)!=ERR_OK) {stop_ntp();return;}
    ntp_ip=*ip;udp_recv(ntp,ntp_received,NULL);
    uint8_t b[48]={0};b[0]=0x23;
    pn_put32(ntp_cookie,pn_millis());pn_put32(ntp_cookie+4,(uint32_t)ntp_token);
    memcpy(b+40,ntp_cookie,8);ntp_started=pn_millis();
    if(datagram_send(ntp,&ntp_ip,123,b,sizeof b)!=PN_OK)stop_ntp();
}
static void poll_ntp(uint32_t now) {
    if(!online())return;
    if((ntp || ntp_dns) && (uint32_t)(now-ntp_started)>10000)stop_ntp();
    if(!ntp && !ntp_dns && (int32_t)(now-ntp_due)>=0) {
        ntp_due=now+60000;ntp_started=now;ntp_dns=true;++ntp_token;
        ip_addr_t ip;err_t e=dns_gethostbyname("pool.ntp.org",&ip,ntp_resolved,(void *)ntp_token);
        if(e==ERR_OK)ntp_resolved(NULL,&ip,(void *)ntp_token);
        else if(e!=ERR_INPROGRESS)ntp_dns=false;
    }
}
void pn_net_poll(bool active) {
    bool up=online();uint32_t now=pn_millis();
    /* Keep the UTC anchor fresh even when offline across millis() wrap. */
    if(utc) {uint32_t seconds=(uint32_t)(now-utc_at)/1000;utc+=seconds;utc_at+=seconds*1000;}
    if(up!=was_up) {
        if(up) {++ups;up_at=now;up_event=true;ntp_due=now;}
        else {++downs;down_at=now;down_event=true;up_event=false;wifi_network_closing();}
        was_up=up;
    }
    poll_ntp(now);
    if(!active)return;
    uint8_t out[PN_PAYLOAD];
    if(down_event && pn_output_ready()) {if(pn_event(0,3,NULL,0))down_event=false;}
    if(up_event && pn_output_ready()) {
        pn_net_status(out);memmove(out+1,out+2,26);
        if(pn_event(0,2,out,27))up_event=false;
    }
    if(pending.busy && !pending.done && (uint32_t)(now-pending.since)>15000)pending_fail(PN_CONNECT_FAILED);
    if(pending.busy && pending.done && pn_output_ready() &&
       pn_ack(pending.seq,pending.channel,pending.status,pending.result,pending.length))pending.busy=false;
    for(unsigned i=0;i<PN_CHANNELS && pn_output_ready();++i) {
        channel *c=&channels[i];uint8_t id=(uint8_t)(i+1);
        if(c->type==1 && !c->opening) {
            if(c->accepted) {
                out[0]=c->listener;memcpy(out+1,c->peer,4);pn_put16(out+5,c->peer_port);
                if(pn_event(id,0x10,out,7))c->accepted=false;
                continue;
            }
            if(c->error) {out[0]=PN_IO_ERROR;if(pn_event(id,0x12,out,1))c->error=false;continue;}
            if(!c->pull && c->head!=c->tail && (int32_t)(now-c->next_push)>=0) {
                unsigned n=peek(c,out,32);
                if(pn_send(0x82,0,id,out,n)) {consume(c,n);c->next_push=now+120;}
                continue;
            }
            if(c->closed && c->head==c->tail && pn_event(id,0x11,NULL,0))close_channel(c);
        }else if(c->type==2) {
            if(c->udp_error) {out[0]=PN_IO_ERROR;if(pn_event(id,0x20,out,1))c->udp_error=false;continue;}
            if(c->datagram) {
                memcpy(out,c->peer,4);pn_put16(out+4,c->peer_port);memcpy(out+6,c->rx,c->udp_length);
                if(pn_send(0x83,0,id,out,c->udp_length+6u))c->datagram=false;
            }
        }
    }
}
void pn_net_command(const pn_frame *f) {
    uint8_t status=PN_OK,out[PN_PAYLOAD];unsigned n=0;channel *c;
    switch(f->opcode) {
    case 0x12:
        status=pn_net_join(pn_config.ssid,pn_config.password);
        break;
    case 0x13:wifi_diag_disconnect();break;
    case 0x14:pn_net_status(out);n=28;break;
    case 0x16:diagnostics(out);n=77;break;
    case 0x20:case 0x30: {
        if(!online()) {status=PN_WIFI_DOWN;break;}
        if(pending.busy) {status=PN_BUSY;break;}
        unsigned size=f->length;const uint8_t *host=f->payload;bool tcp=f->opcode==0x30;
        if(tcp) {
            if(size<4 || size!=4u+host[0]) {status=PN_BAD_LENGTH;break;}
            size=host[0];++host;
        }
        if(!size || size>253) {status=PN_BAD_LENGTH;break;}
        if(memchr(host,0,size)) {status=PN_BAD_ARGUMENT;break;}
        int slot=tcp?free_slot():-1;
        if(tcp && slot<0) {status=PN_NO_SLOT;break;}
        uint16_t port=tcp?pn_u16(host+size):0;
        uint8_t flags=tcp?host[size+2]:0;
        if(tcp && (!port || (flags&~3u))) {status=PN_BAD_ARGUMENT;break;}
        memset(&pending,0,sizeof pending);pending.busy=true;pending.tcp=tcp;
        pending.seq=f->seq;pending.channel=f->channel;pending.slot=slot;
        pending.port=port;pending.flags=flags;pending.since=pn_millis();++token;
        if(tcp) {channels[slot].type=1;channels[slot].opening=true;}
        char name[254];memcpy(name,host,size);name[size]=0;ip_addr_t ip;
        err_t e=dns_gethostbyname(name,&ip,resolved,(void *)token);
        if(e==ERR_OK)resolved(NULL,&ip,(void *)token);
        else if(e!=ERR_INPROGRESS)pending_fail(PN_CONNECT_FAILED);
        return;
    }
    case 0x31:case 0x32:case 0x35:
        c=get(f->channel,1);
        if(!c || c->opening || c->accepted) {status=PN_BAD_CHANNEL;break;}
        if(f->opcode==0x31)close_channel(c);
        else if(f->opcode==0x32) {
            unsigned written=0;
            if(c->tcp && !c->closed) {
                written=f->length;if(written>tcp_sndbuf(c->tcp))written=tcp_sndbuf(c->tcp);
                if(written && tcp_write(c->tcp,f->payload,(u16_t)written,TCP_WRITE_FLAG_COPY)!=ERR_OK)written=0;
                if(written)(void)tcp_output(c->tcp);
            }
            status=written==f->length?PN_OK:PN_IO_ERROR;pn_put16(out,(uint16_t)written);n=2;
        }else {
            if(f->length!=0 && f->length!=2) {status=PN_BAD_LENGTH;break;}
            unsigned max=f->length?pn_u16(f->payload):32;if(max>511)max=511;
            n=peek(c,out,max);
            if(pn_ack(f->seq,f->channel,PN_OK,out,n))consume(c,n);
            return;
        }break;
    case 0x33: {
        if(!online()) {status=PN_WIFI_DOWN;break;}
        if(f->length!=2) {status=PN_BAD_LENGTH;break;}
        uint16_t port=pn_u16(f->payload);if(!port) {status=PN_BAD_ARGUMENT;break;}
        unsigned slot;for(slot=0;slot<PN_LISTENERS && listeners[slot];++slot) { }
        if(slot==PN_LISTENERS) {status=PN_NO_SLOT;break;}
        struct tcp_pcb *pcb=tcp_new();if(!pcb) {status=PN_NO_SLOT;break;}
        if(tcp_bind(pcb,IP_ADDR_ANY,port)!=ERR_OK) {tcp_abort(pcb);status=PN_IO_ERROR;break;}
        struct tcp_pcb *listener=tcp_listen(pcb);
        if(!listener) {tcp_abort(pcb);status=PN_NO_SLOT;break;}
        listeners[slot]=listener;tcp_arg(listener,(void *)(uintptr_t)(0x80+slot));tcp_accept(listener,accepted);
        out[0]=(uint8_t)(0x80+slot);pn_put16(out+1,port);n=3;break;
    }
    case 0x34:
        if(f->channel<0x80 || f->channel>=0x80+PN_LISTENERS || !listeners[f->channel-0x80])status=PN_BAD_CHANNEL;
        else {(void)tcp_close(listeners[f->channel-0x80]);listeners[f->channel-0x80]=NULL;}
        break;
    case 0x40: {
        if(!online()) {status=PN_WIFI_DOWN;break;}
        if(f->length!=2) {status=PN_BAD_LENGTH;break;}
        int slot=free_slot();if(slot<0) {status=PN_NO_SLOT;break;}
        c=&channels[slot];c->udp=udp_new();
        if(!c->udp) {status=PN_NO_SLOT;break;}
        if(udp_bind(c->udp,IP_ADDR_ANY,pn_u16(f->payload))!=ERR_OK) {close_channel(c);status=PN_IO_ERROR;break;}
        c->type=2;udp_recv(c->udp,udp_received,c);
        out[0]=(uint8_t)(slot+1);pn_put16(out+1,c->udp->local_port);n=3;break;
    }
    case 0x41:case 0x42:
        c=get(f->channel,2);if(!c) {status=PN_BAD_CHANNEL;break;}
        if(f->opcode==0x41)close_channel(c);
        else {
            if(f->length<6) {status=PN_BAD_LENGTH;break;}
            uint16_t port=pn_u16(f->payload+4);if(!port) {status=PN_BAD_ARGUMENT;break;}
            ip_addr_t ip;ip_from(&ip,f->payload);
            status=datagram_send(c->udp,&ip,port,f->payload+6,f->length-6);
            pn_put16(out,status==PN_OK?f->length-6:0);n=2;
        }break;
    case 0x60:
        out[0]=utc!=0;pn_put32(out+1,utc?utc+(uint32_t)(pn_millis()-utc_at)/1000:0);
        pn_put32(out+5,pn_millis());n=9;break;
    default:status=PN_BAD_OPCODE;break;
    }
    (void)pn_ack(f->seq,f->channel,status,out,n);
}
