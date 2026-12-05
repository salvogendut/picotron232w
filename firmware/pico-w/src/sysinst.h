/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef REV_D_SYSINST_H
#define REV_D_SYSINST_H
#include "perrynet.h"
#include "tcp_serial.h"

/* Nonblocking USB setup. Platform callbacks run on core 0, outside interrupts.
   No heap, terminal reads, bus writes or credential logging in this module. */
typedef struct {
    char ssid[33]; /* current association target, NOT saved credentials */
    bool radio,connected,wifi,armed,wanted,bssid_valid;
    int link;
    int32_t rssi;
    uint8_t ip[4],mask[4],gateway[4],dns[4],mac[6],bssid[6];
    uint32_t baud,actual_baud,pending_baud,fault;
    tcp_serial_status bridge;
    uint32_t rx_dropped,uart_errors;
    const char *reset_notice; /* factory reset result for this boot */
} sysinst_status;
typedef struct {
    void (*write)(const char *text);
    void (*load)(pn_settings *settings);
    uint8_t (*save)(const pn_settings *settings);
    uint8_t (*join)(const pn_settings *settings);
    void (*status)(sysinst_status *status);
    bool (*set_bridge)(bool enable);
    void (*factory_reset)(void);
} sysinst_ops;
typedef struct {
    const sysinst_ops *ops;
    pn_settings draft;
    bool active,dirty,overflow,skip_lf;
    unsigned field,used,escape;
    uint32_t refreshed;
    char input[65];
} sysinst;
void sysinst_open(sysinst *ui,const sysinst_ops *ops);
void sysinst_close(sysinst *ui); /* also used on USB disconnect; wipes secrets */
void sysinst_input(sysinst *ui,int c);
void sysinst_poll(sysinst *ui,uint32_t now_ms);
void sysinst_show_status(sysinst *ui);
#endif
