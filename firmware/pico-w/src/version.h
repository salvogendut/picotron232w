#ifndef REV_D_VERSION_H
#define REV_D_VERSION_H
#define REV_D_VERSION "1.0.0-bridge-dev.2"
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
