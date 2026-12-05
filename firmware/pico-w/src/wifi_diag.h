#ifndef REV_D_WIFI_DIAG_H
#define REV_D_WIFI_DIAG_H
#include <stdbool.h>
#include <stdint.h>

/* Core 0 only. Scan requires the bus disarmed; association/polling may coexist
   with core-1 bus service. Timer gates watchdog feeds on driver progress. */
extern volatile bool wifi_diag_busy;
extern volatile uint32_t wifi_diag_deadline;
int wifi_diag_join(const char *ssid, const char *password);
void wifi_diag_disconnect(void);
bool wifi_diag_radio(void);
int wifi_diag_link(void);
const char *wifi_diag_ssid(void); /* active association target; empty when radio is off */
void wifi_diag_quiet(bool quiet); /* suppress asynchronous console logs during sysinst */
void wifi_network_closing(void); /* core-0 hook, before driver/netif teardown */
void wifi_diag_scan(void);
void wifi_diag_status(void);
void wifi_diag_poll(void);
void wifi_diag_command(const char *line, bool scan_allowed, bool healthy);
void wifi_diag_erase(void *buffer, unsigned size);
#endif
