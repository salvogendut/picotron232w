/* SPDX-License-Identifier: GPL-3.0-or-later
   PerryNet protocol v1 port; see compat/perrynet/provenance.json. */
#ifndef REV_D_PERRYNET_H
#define REV_D_PERRYNET_H
#include "bridge.h"
#define PN_PAYLOAD 512u
#define PN_WIRE_MAX (2u*(PN_PAYLOAD+8u)+2u)
#define PN_CHANNELS 8u
#define PN_LISTENERS 2u
enum { PN_OK, PN_BAD_FRAME, PN_BAD_OPCODE, PN_BAD_LENGTH, PN_BAD_CHANNEL,
       PN_NO_SLOT, PN_WIFI_DOWN, PN_CONNECT_FAILED, PN_IO_ERROR, PN_UNSUPPORTED,
       PN_BUSY, PN_BAD_ARGUMENT };
typedef struct { uint8_t opcode,seq,channel; uint16_t length; const uint8_t *payload; } pn_frame;
enum startup_mode { START_RS232, START_PERRYNET, START_BRIDGE };
#define DEFAULT_BRIDGE_PORT 2323u
typedef struct {
    uint32_t baud; /* PerryNet's virtual UART; separate from the DB9 UART. */
    char ssid[33],password[65];
    uint32_t serial_baud;
    uint8_t startup_mode;
    bool auto_join;
    uint16_t bridge_port;
} pn_settings;
void pn_settings_defaults(pn_settings *settings);
bool pn_serial_baud_supported(uint32_t baud);
extern pn_settings pn_config;
void pn_init(network_bridge *bridge);
void pn_poll(void);
bool pn_active(void);
bool pn_send(uint8_t op,uint8_t seq,uint8_t channel,const uint8_t *payload,size_t n);
bool pn_ack(uint8_t seq,uint8_t channel,uint8_t status,const uint8_t *data,size_t n);
bool pn_event(uint8_t channel,uint8_t event,const uint8_t *data,size_t n);
bool pn_output_ready(void);
uint16_t pn_crc(const uint8_t *p,size_t n);
uint16_t pn_u16(const uint8_t *p);
uint32_t pn_u32(const uint8_t *p);
void pn_put16(uint8_t *p,uint16_t v);
void pn_put32(uint8_t *p,uint32_t v);
/* Core-0 platform adapter. No calls into it from bus service or an ISR. */
void pn_net_init(void);
void pn_net_reset(void);
void pn_net_poll(bool active);
void pn_bridge_poll(bool allow_auto_join);
void pn_net_command(const pn_frame *f);
uint8_t pn_net_join(const char *ssid,const char *password);
void pn_net_status(uint8_t out[28]);
uint32_t pn_millis(void);
bool pn_settings_load(pn_settings *out);
uint8_t pn_settings_save(const pn_settings *settings);
#endif
