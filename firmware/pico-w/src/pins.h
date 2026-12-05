#ifndef REV_D_PINS_H
#define REV_D_PINS_H

enum {
    PIN_TX = 0, PIN_RX = 1, PIN_DATA = 2,
    PIN_DIR = 10, PIN_DISABLE = 11,
    PIN_A0 = 12, PIN_A5 = 13, PIN_A10 = 14, PIN_M1 = 15,
    PIN_IORQ = 16, PIN_RD = 17, PIN_WR = 18, PIN_RESET = 19,
    PIN_CLK = 20, PIN_READY = 21, PIN_WAIT = 22,
    PIN_WL_REG_ON = 23
};
#define DATA_MASK (0xffu << PIN_DATA)
#define CONTROL_MASK (0x7fu << PIN_A5)
#define READ_CONTROL 0x64u
#define WRITE_CONTROL 0x54u
#endif
