/* Test adapter for the real pn_net.c / perrynet.c / pn_store.c. Uses pinned
   lwIP headers, controlled callbacks and a flash NOR model; no radio required. */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include "pico/cyw43_arch.h"
#include "perrynet.h"
#include "tcp_serial.h"
#include "pn_store.h"
#include "wifi_diag.h"
#include "lwip/tcp.h"
#include "lwip/udp.h"
#include "lwip/dns.h"
static uint32_t now_ms;
static int wifi_link;
static int simulated_join_link=1;
static unsigned join_count;
static network_bridge bridge;
static uint8_t flash[8192];
static int program_limit=256;
static bool flash_initialized;
static unsigned tcp_credited,tcp_written,udp_written;
static uint8_t *capture_tcp;
static size_t capture_left;
static bool fail_tcp_write,fail_tcp_bind;
static struct tcp_pcb *last_tcp,*last_listener;
static struct udp_pcb *last_udp;
static dns_found_callback dns_callback;
static void *dns_arg;
static bool defer_dns,allow_ntp;
static uint8_t ntp_request[48];
cyw43_t cyw43_state;
const ip_addr_t ip_addr_any={0};
uint64_t get_absolute_time(void) { return (uint64_t)now_ms*1000; }
uint32_t to_ms_since_boot(uint64_t time) { return time/1000; }
bool wifi_diag_radio(void) { return wifi_link>0; }
int wifi_diag_link(void) { return wifi_link; }
void wifi_diag_disconnect(void) { wifi_network_closing();wifi_link=0; }
int wifi_diag_join(const char *ssid,const char *password) {
    ++join_count;
    (void)ssid;(void)password;wifi_diag_disconnect();wifi_link=simulated_join_link;return wifi_link<0?wifi_link:0;
}
int cyw43_wifi_get_rssi(cyw43_t *s,int32_t *rssi) { (void)s;*rssi=-42;return 0; }
int cyw43_wifi_get_bssid(cyw43_t *s,uint8_t *b) { (void)s;memset(b,0x55,6);return 0; }
const uint8_t *pn_store_flash(void) { return flash; }
bool pn_store_erase(unsigned at) { assert(at==0 || at==4096);memset(flash+at,255,4096);return true; }
bool pn_store_program(unsigned at,const uint8_t *p) {
    for(int i=0;i<program_limit;++i) {assert(flash[at+i]==255);flash[at+i]&=p[i];}
    return program_limit==256;
}
const ip_addr_t *dns_getserver(u8_t n) { (void)n;static ip_addr_t ip;IP_ADDR4(&ip,8,8,8,8);return &ip; }
err_t dns_gethostbyname(const char *host,ip_addr_t *ip,dns_found_callback found,void *arg) {
    if(!strcmp(host,"pool.ntp.org") && !allow_ntp)return ERR_ARG; /* clock test injects a reply separately */
    if(defer_dns) {dns_callback=found;dns_arg=arg;return ERR_INPROGRESS;}
    IP_ADDR4(ip,192,0,2,10);return ERR_OK;
}
struct tcp_pcb *tcp_new(void) {
    struct tcp_pcb *p=calloc(1,sizeof *p);assert(p);p->snd_buf=2048;last_tcp=p;return p;
}
void tcp_arg(struct tcp_pcb *p,void *a) { p->callback_arg=a; }
void tcp_recv(struct tcp_pcb *p,tcp_recv_fn f) { p->recv=f; }
void tcp_err(struct tcp_pcb *p,tcp_err_fn f) { p->errf=f; }
void tcp_accept(struct tcp_pcb *p,tcp_accept_fn f) { ((struct tcp_pcb_listen *)p)->accept=f; }
void tcp_abort(struct tcp_pcb *p) { if(p==last_tcp)last_tcp=NULL;free(p); }
err_t tcp_close(struct tcp_pcb *p) { if(p==last_listener)last_listener=NULL;tcp_abort(p);return ERR_OK; }
err_t tcp_bind(struct tcp_pcb *p,const ip_addr_t *ip,u16_t port) { (void)ip;p->local_port=port;return fail_tcp_bind?ERR_USE:ERR_OK; }
struct tcp_pcb *tcp_listen_with_backlog_and_err(struct tcp_pcb *p,u8_t backlog,err_t *err) {
    (void)backlog;if(err)*err=ERR_OK;last_listener=p;return p;
}
struct tcp_pcb *tcp_listen_with_backlog(struct tcp_pcb *p,u8_t backlog) { return tcp_listen_with_backlog_and_err(p,backlog,NULL); }
err_t tcp_connect(struct tcp_pcb *p,const ip_addr_t *ip,u16_t port,tcp_connected_fn fn) {
    p->remote_ip=*ip;p->remote_port=port;p->local_port=49152;p->connected=fn;
    IP_ADDR4(&p->local_ip,192,0,2,20);return ERR_OK;
}
err_t tcp_write(struct tcp_pcb *p,const void *data,u16_t n,u8_t flags) {
    assert(flags & TCP_WRITE_FLAG_COPY);
    if(fail_tcp_write)return ERR_MEM;
    if(capture_tcp) {
        assert(n<=capture_left);memcpy(capture_tcp,data,n);capture_tcp+=n;capture_left-=n;
    }
    assert(n<=p->snd_buf);p->snd_buf-=n;tcp_written+=n;return ERR_OK;
}
err_t tcp_output(struct tcp_pcb *p) { (void)p;return ERR_OK; }
void tcp_recved(struct tcp_pcb *p,u16_t n) { (void)p;tcp_credited+=n; }
struct udp_pcb *udp_new(void) { struct udp_pcb *p=calloc(1,sizeof *p);assert(p);last_udp=p;return p; }
void udp_remove(struct udp_pcb *p) { if(p==last_udp)last_udp=NULL;free(p); }
err_t udp_bind(struct udp_pcb *p,const ip_addr_t *ip,u16_t port) { (void)ip;p->local_port=port?port:50000;return ERR_OK; }
void udp_recv(struct udp_pcb *p,udp_recv_fn fn,void *arg) { p->recv=fn;p->recv_arg=arg; }
err_t udp_sendto(struct udp_pcb *p,struct pbuf *b,const ip_addr_t *ip,u16_t port) {
    (void)p;(void)ip;udp_written+=b->tot_len;
    if(port==123 && b->tot_len==48)memcpy(ntp_request,b->payload,48);
    return ERR_OK;
}
struct pbuf *pbuf_alloc(pbuf_layer layer,u16_t n,pbuf_type type) {
    (void)layer;(void)type;struct pbuf *p=calloc(1,sizeof *p);assert(p);p->payload=malloc(n?n:1);
    assert(p->payload);p->len=p->tot_len=n;return p;
}
u8_t pbuf_free(struct pbuf *p) { unsigned n=0;while(p) {struct pbuf *next=p->next;free(p->payload);free(p);p=next;++n;}return n; }
err_t pbuf_take(struct pbuf *p,const void *data,u16_t n) { assert(n<=p->len);memcpy(p->payload,data,n);return ERR_OK; }
u16_t pbuf_copy_partial(const struct pbuf *p,void *data,u16_t n,u16_t offset) {
    assert(offset+n<=p->len);memcpy(data,(uint8_t *)p->payload+offset,n);return n;
}
/* Python-facing harness. Real engine/backend, observable callback scheduling. */
void test_boot(void) {
    pn_net_reset();wifi_diag_disconnect();memset(&bridge,0,sizeof bridge);
    if(!flash_initialized) {memset(flash,255,sizeof flash);flash_initialized=true;}
    program_limit=256;pn_store_init(false);pn_init(&bridge);tcp_credited=tcp_written=udp_written=0;
}
void test_mode(int wifi) {
    uint32_t gen=(bridge.request>>1)+1;bridge_store(&bridge.request,(gen<<1)|(wifi?1:0));pn_poll();
}
void test_feed(const uint8_t *p,unsigned n) { assert(bridge_write(&bridge.to_net,p,n));pn_poll(); }
unsigned test_read(uint8_t *p,unsigned max) { unsigned n=0;while(n<max && bridge_read(&bridge.from_net,p+n))++n;return n; }
void test_poll(unsigned ms) { now_ms+=ms;pn_poll(); }
void test_link(int up) { wifi_link=up?3:0;pn_poll(); }
void test_dns_defer(int on) { defer_dns=on; }
void test_dns_reply(int success) { assert(dns_callback);ip_addr_t ip;IP_ADDR4(&ip,192,0,2,10);dns_callback("test",success?&ip:NULL,dns_arg);dns_callback=NULL;pn_poll(); }
void test_connect(void) { assert(last_tcp && last_tcp->connected);last_tcp->connected(last_tcp->callback_arg,last_tcp,ERR_OK);pn_poll(); }
int test_tcp_rx(const uint8_t *data,unsigned n) {
    assert(last_tcp && last_tcp->recv);struct pbuf *p=pbuf_alloc(PBUF_RAW,n,PBUF_RAM);pbuf_take(p,data,n);
    err_t e=last_tcp->recv(last_tcp->callback_arg,last_tcp,p,ERR_OK);
    if(e!=ERR_OK)pbuf_free(p);
    return e;
}
void test_tcp_fin(void) { assert(last_tcp);last_tcp->recv(last_tcp->callback_arg,last_tcp,NULL,ERR_OK);pn_poll(); }
void test_tcp_error(void) { assert(last_tcp);tcp_err_fn fn=last_tcp->errf;void *a=last_tcp->callback_arg;tcp_abort(last_tcp);fn(a,ERR_RST);pn_poll(); }
void test_accept(void) { assert(last_listener);struct tcp_pcb *p=tcp_new();IP_ADDR4(&p->remote_ip,192,0,2,11);p->remote_port=1234;((struct tcp_pcb_listen *)last_listener)->accept(last_listener->callback_arg,p,ERR_OK);pn_poll(); }
void test_udp_rx(const uint8_t *data,unsigned n) { assert(last_udp);struct pbuf *p=pbuf_alloc(PBUF_RAW,n,PBUF_RAM);pbuf_take(p,data,n);ip_addr_t ip;IP_ADDR4(&ip,192,0,2,12);last_udp->recv(last_udp->recv_arg,last_udp,p,&ip,4321); }
unsigned test_credit(void) { return tcp_credited; }
void test_torn(int n) { program_limit=n; }
void test_fill_output(void) { uint8_t b[BRIDGE_SIZE];memset(b,0xaa,sizeof b);assert(bridge_write(&bridge.from_net,b,bridge_free(&bridge.from_net))); }

void test_ntp_enable(void) { allow_ntp=true; }
void test_ntp_reply(int valid) {
    assert(last_udp);uint8_t b[48]={0};b[0]=0x24;b[1]=1;
    memcpy(b+24,ntp_request+40,8);if(!valid)b[24]^=1;
    uint32_t stamp=1800000000u+2208988800u;
    for(unsigned i=0;i<4;++i)b[40+i]=(uint8_t)(stamp>>(24-8*i));
    struct pbuf *p=pbuf_alloc(PBUF_RAW,48,PBUF_RAM);pbuf_take(p,b,48);
    ip_addr_t ip;IP_ADDR4(&ip,192,0,2,10);
    last_udp->recv(last_udp->recv_arg,last_udp,p,&ip,123);
}

/* ROM diagnostics can control connection outcomes without changing firmware. */
void test_join_outcome(int link) { simulated_join_link=link; }
void test_link_state(int link) { wifi_link=link;pn_poll(); }
unsigned test_join_count(void) {return join_count;}
int test_set_startup(unsigned rate,unsigned mode,int auto_join) {
    pn_config.serial_baud=rate;pn_config.startup_mode=(uint8_t)mode;pn_config.auto_join=auto_join!=0;
    return pn_settings_save(&pn_config);
}
unsigned test_startup(unsigned field) {
    return field==0?pn_config.serial_baud:field==1?pn_config.startup_mode:pn_config.auto_join;
}
void test_boot_wifi(void) {
    test_boot();bridge_store(&bridge.request,3);pn_init(&bridge);pn_poll();
    assert(pn_active() && bridge_load(&bridge.acknowledge)==3);
}

/* Advance the UART worker's handoff, independently of the network poll. */
static void uart_ack(enum serial_owner owner) {
    uint32_t generation=bridge_load(&bridge_uart.request);
    assert(serial_owner_of(generation)==owner);
    tcp_serial_uart_ack(&bridge_uart,generation);
}
void test_tcp_serial(void) {
    uint8_t input[BRIDGE_SIZE],serial_output[BRIDGE_SIZE],tcp_output[BRIDGE_SIZE];
    for(unsigned i=0;i<BRIDGE_SIZE;++i) {
        input[i]=(uint8_t)(i/256+i);
        serial_output[i]=(uint8_t)~input[i];
    }
    test_boot();test_mode(0);test_link(1);
    tcp_serial_enable(49232,9600);
    pn_bridge_poll(false);assert(!last_listener && bridge_uart.baud==9600);
    uart_ack(SERIAL_LISTEN);
    fail_tcp_bind=true;pn_bridge_poll(false);assert(!last_listener && bridge_status.net_errors);
    fail_tcp_bind=false;test_poll(1000);pn_bridge_poll(false);
    assert(last_listener && last_listener->local_port==49232);
    test_accept();struct tcp_pcb *first=last_tcp;
    assert(bridge_status.connected && bridge_status.peer[3]==11 && bridge_status.peer_port==1234);
    assert(test_tcp_rx(input,64)==ERR_MEM); /* core 1 has not flushed the old FIFO yet */
    uart_ack(SERIAL_CLIENT);
    test_accept();assert(!last_tcp && bridge_status.connected);last_tcp=first;

    /* Chained pbufs and backpressure in both directions. */
    struct pbuf *p=pbuf_alloc(PBUF_RAW,37,PBUF_RAM);
    p->next=pbuf_alloc(PBUF_RAW,BRIDGE_SIZE-37,PBUF_RAM);
    pbuf_take(p,input,37);pbuf_take(p->next,input+37,BRIDGE_SIZE-37);p->tot_len=BRIDGE_SIZE;
    assert(first->recv(first->callback_arg,first,p,ERR_OK)==ERR_OK);
    assert(test_tcp_rx(input,1)==ERR_MEM && tcp_credited==0);
    assert(bridge_write(&bridge_uart.from_uart,serial_output,BRIDGE_SIZE));
    assert(!bridge_write(&bridge_uart.from_uart,serial_output,1));
    capture_tcp=tcp_output;capture_left=sizeof tcp_output;
    fail_tcp_write=true;pn_bridge_poll(false);
    assert(bridge_count(&bridge_uart.from_uart)==BRIDGE_SIZE && capture_left==BRIDGE_SIZE);
    fail_tcp_write=false;first->snd_buf=0;pn_bridge_poll(false);
    assert(capture_left==BRIDGE_SIZE);
    for(unsigned i=0;i<BRIDGE_SIZE;++i) {
        uint8_t b;assert(bridge_read(&bridge_uart.to_uart,&b) && b==input[i]);
        if(i%37==0) {
            first->snd_buf=37;pn_bridge_poll(false);assert(tcp_credited==i+1);
        }
    }
    first->snd_buf=1024;pn_bridge_poll(false);
    assert(tcp_credited==BRIDGE_SIZE && capture_left==0 && !memcmp(tcp_output,serial_output,BRIDGE_SIZE));
    capture_tcp=NULL;

    /* FIN waits for the physical transmitter to drain after its last write. */
    test_tcp_fin();pn_bridge_poll(false);assert(bridge_status.connected);
    bridge_store(&bridge_uart.drained_tail,BRIDGE_SIZE);pn_bridge_poll(false);
    assert(!bridge_status.connected && bridge_status.listening);
    for(unsigned i=0;i<12;++i) {
        uart_ack(SERIAL_LISTEN);test_accept();uart_ack(SERIAL_CLIENT);
        assert(!bridge_count(&bridge_uart.from_uart) && !bridge_count(&bridge_uart.to_uart));
        assert(test_tcp_rx(input,12)==ERR_OK && bridge_write(&bridge_uart.from_uart,serial_output,12));
        test_tcp_error();assert(!bridge_status.connected);
    }
    uart_ack(SERIAL_LISTEN);test_accept();uart_ack(SERIAL_CLIENT);
    /* Association loss retires both PCBs and the old queues. An explicit
       radio-off can suppress retries; otherwise saved auto-join recovers. */
    assert(test_tcp_rx(input,12)==ERR_OK);
    strcpy(pn_config.ssid,"Bridge test");pn_config.auto_join=true;
    test_link(0);pn_bridge_poll(false);
    assert(!bridge_status.listening && !bridge_status.connected && !last_listener);
    uart_ack(SERIAL_LISTEN);assert(!bridge_count(&bridge_uart.to_uart));
    unsigned attempts=join_count;test_poll(10000);pn_bridge_poll(false);assert(join_count==attempts);
    test_join_outcome(-2);pn_bridge_poll(true);assert(join_count==attempts+1);
    test_poll(9999);pn_bridge_poll(true);assert(join_count==attempts+1);
    test_join_outcome(1);test_poll(1);pn_bridge_poll(true);assert(join_count==attempts+2);
    test_link(1);pn_bridge_poll(true);assert(last_listener && last_listener->local_port==49232);
    test_accept();uart_ack(SERIAL_CLIENT);tcp_serial_disable();
    assert(!last_listener && !last_tcp && !bridge_status.enabled);
    uart_ack(SERIAL_CPC);pn_bridge_poll(true);assert(!last_listener);
}
