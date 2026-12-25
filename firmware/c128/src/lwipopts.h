#ifndef C128_LWIPOPTS_H
#define C128_LWIPOPTS_H
/* All lwIP and CYW43 work runs on core 0 (pico_cyw43_arch_lwip_poll).
   Core 1 serves the C128 bus and never enters the network stack. */
#define NO_SYS 1
#define LWIP_SOCKET 0
#define LWIP_NETCONN 0
#define LWIP_IPV4 1
#define LWIP_IPV6 0
#define LWIP_DHCP 1
#define LWIP_DNS 1
#define LWIP_UDP 1
#define LWIP_TCP 1
#define LWIP_RAW 0
#define LWIP_ICMP 1
#define LWIP_NETIF_HOSTNAME 1
#define LWIP_NETIF_STATUS_CALLBACK 1
#define LWIP_NETIF_LINK_CALLBACK 1
#ifndef MEM_ALIGNMENT
#define MEM_ALIGNMENT 4
#endif
/* Four connections like the ESP firmware, each able to hold a full window. */
#define MEM_SIZE 24000
#define PBUF_POOL_SIZE 16
#define MEMP_NUM_UDP_PCB 8
#define MEMP_NUM_TCP_PCB 8
#define MEMP_NUM_TCP_PCB_LISTEN 4
#define MEMP_NUM_TCP_SEG 64
#define MEMP_NUM_SYS_TIMEOUT (LWIP_NUM_SYS_TIMEOUT_INTERNAL + 2)
#define TCP_MSS 1460
#define TCP_WND (4 * TCP_MSS)
#define TCP_SND_BUF (4 * TCP_MSS)
#define TCP_SND_QUEUELEN ((4 * TCP_SND_BUF) / TCP_MSS)
#define LWIP_TCP_KEEPALIVE 1
#define DNS_TABLE_SIZE 4
#define DNS_MAX_SERVERS 2
#define LWIP_STATS 0

/* SNTP for the 'G' (date and time) command. */
#define SNTP_SERVER_DNS 1
#define SNTP_MAX_SERVERS 1
void net_sntp_set(unsigned long sec);
#define SNTP_SET_SYSTEM_TIME(sec) net_sntp_set((unsigned long)(sec))
#endif
