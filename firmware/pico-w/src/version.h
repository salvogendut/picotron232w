#ifndef REV_D_VERSION_H
#define REV_D_VERSION_H
#ifndef PICOTRON_RS232_ONLY
#define PICOTRON_RS232_ONLY 0
#endif
#define PICOTRON_RS232_VERSION "1.0.0-rs232.1"
#if !PICOTRON_RS232_ONLY
#define REV_D_VERSION "1.0.0-bridge-dev.4"
#else
#define REV_D_VERSION PICOTRON_RS232_VERSION
#endif
#define REV_D_VERSION_MAJOR 1
#define REV_D_VERSION_MINOR 0
#ifndef REV_D_AUTOSTART
#define REV_D_AUTOSTART 0
#endif
#if REV_D_AUTOSTART
#define REV_D_IMAGE "cpc"
#else
#define REV_D_IMAGE "bench"
#endif
#endif
