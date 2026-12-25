/* SPDX-License-Identifier: GPL-3.0-or-later
   Hayes-style Wi-Fi modem behind the 6551, for Pico W / Pico 2 W boards.
   Runs on core 0. Terminal programs that know a SwiftLink and a modem (CCGMS,
   Novaterm, DesTerm, QTERM, PICOTERM-128) dial Telnet BBSes with it:

     ATDT host:port   (or ATDT host port; port 23 if omitted)

   Command mode: AT commands end with CR. E V Q H O Z I &F &W &C &D &V,
   NETn (Telnet negotiation on/off), $SSID=, $PASS=, $JOIN, $SCAN, A/.
   Online mode: bytes pass through; +++ with one second of silence on both
   sides returns to command mode; DTR off hangs up (&D2, the default).

   The byte streams come from bus.c (or the host tests) through the
   modem_io_* functions below. */
#ifndef C128_MODEM_H
#define C128_MODEM_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint8_t echo;       /* E: echo commands */
    uint8_t verbose;    /* V: word results (1) or numbers (0) */
    uint8_t quiet;      /* Q: no result codes */
    uint8_t telnet;     /* NET: answer Telnet negotiation, double IAC */
    uint8_t dcd_mode;   /* &C: 0 DCD always on, 1 DCD follows the connection */
    uint8_t dtr_mode;   /* &D: 0 ignore DTR, 2 hang up when DTR goes off */
} modem_cfg_t;

/* Defaults for AT&F and blank flash (also used by the boards without Wi-Fi). */
static inline void modem_cfg_defaults(modem_cfg_t *c) {
    *c = (modem_cfg_t){ .echo = 1, .verbose = 1, .quiet = 0, .telnet = 1, .dcd_mode = 1, .dtr_mode = 2 };
}

void modem_init(const modem_cfg_t *cfg);
void modem_reset(void);                 /* C128 reset: hang up, stored settings, command mode */
void modem_poll(void);                  /* call often; never blocks except while dialling */
bool modem_online(void);                /* TCP connection up (carrier) */
bool modem_dcd(void);                   /* DCD as the 6551 should show it */
bool modem_command_mode(void);
const modem_cfg_t *modem_cfg(void);

/* Supplied by bus.c, or by the host tests. */
int modem_io_getc(void);                        /* byte the C128 sent, -1 if none */
uint32_t modem_io_space(void);                  /* room toward the C128 */
bool modem_io_write(const uint8_t *d, uint32_t n);  /* all or nothing */
bool modem_io_dtr(void);                        /* 6551 DTR */
uint32_t modem_io_baud(void);                   /* 6551 rate, for CONNECT */
bool modem_io_active(void);                     /* the 6551 is linked to the modem */
bool modem_io_save(const modem_cfg_t *c);       /* AT&W: modem settings (not the link) */
void modem_io_load(modem_cfg_t *c);             /* ATZ: stored settings */
#endif
