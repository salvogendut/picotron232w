; PICOTERM MSX - 80-column Telnet and RS232 terminal for PICOTRON/232/W MSX
; MSX2 or later (V9938 TEXT 2), MSX-DOS 1 or 2. Assemble with RASM:
;     rasm picoterm.s
; The build script (../build.py) generates font_ext.s, assembles and packages.
;
; Network: any TCP/IP UNAPI implementation (ROM, mapped RAM or page 3), such
; as the ESP UNAPI BIOS on the PICOTRON MSX cartridge. Serial: a 16550 at
; port 80h or 20h, as on the cartridge's DB9.

; ------------------------------------------------------------- MSX system
RDSLT   equ #000C               ; read a byte in another slot (DOS page 0)
CALSLT  equ #001C               ; call an address in another slot
BDOS    equ #0005
TPATOP  equ #0006               ; DOS: first byte above the TPA
CGTABL  equ #0004               ; main ROM: address of the character font
MSXVER  equ #002D               ; main ROM: 0 MSX1, 1 MSX2, 2 MSX2+, 3 turbo R
INITXT  equ #006C               ; main ROM: SCREEN 0 at LINL40 columns
ARG     equ #F847               ; 16-byte work area: UNAPI identifier
FNKSTR  equ #F87F               ; 10 function key strings of 16 bytes
LINL40  equ #F3AE
PUTPNT  equ #F3F8               ; keyboard buffer write pointer
GETPNT  equ #F3FA               ; and read pointer
KEYBUF  equ #FBF0               ; 40-byte keyboard ring
KEYEND  equ #FC18
NEWKEY  equ #FBE5               ; keyboard matrix, 0 = pressed
HOKVLD  equ #FB20               ; bit 0: EXTBIO hook installed
INTFLG  equ #FC9B               ; CTRL+STOP sets 3
JIFFY   equ #FC9E               ; counts VDP interrupts
EXPTBL  equ #FCC1               ; slot of the main ROM
RG8SAV  equ #FFE7
RG9SAV  equ #FFE8
EXTBIO  equ #FFCA

VDP_DATA equ #98
VDP_CTRL equ #99
PSG_SEL  equ #A0
PSG_WR   equ #A1
PSG_RD   equ #A2

; VRAM layout (TEXT 2, 26.5 rows: the name table runs past #0800)
V_NAME  equ #0000               ; 27 rows x 80
V_BLINK equ #0A00               ; 27 rows x 10 bytes, bit 7 = leftmost
V_PAT   equ #1000               ; 256 patterns x 8

; ---------------------------------------------- work areas (page aligned)
; Page 1 holds data no UNAPI implementation sees; page 2 holds every
; buffer passed to one (the TCP/IP UNAPI lets implementations refuse page 1).
CLASS    equ #5000              ; character class: 0 = draw in the fast path
ROWS     equ #5100              ; 25 rows x 128: 80 chars, 10 attr, flag
ROW_ATTR equ 80                 ; offset of the 10 highlight bytes
ROW_FLAG equ 90                 ; non-zero when any highlight bit may be set
STATROW  equ #5D80              ; row 25, the status bar (same layout)
TMPROW   equ #5E00              ; 80 chars + 80 attr bytes for ICH/DCH
rowptr   equ #5F00              ; 26 words: row -> buffer (25 = STATROW)
dirty    equ #5F80              ; 26 bytes: row needs copying to VRAM
FONTBUF  equ #6000              ; 2 KB pattern table, built at start-up
WORK_END equ #6800

RXBUF    equ #8000              ; received data, NUL-terminated (4096 + 1):
RX_MAX   equ 4096               ; one flush serves up to 4 KB of a flood
TXBUF    equ #9100              ; bytes waiting to be sent (256)
HOSTZ    equ #9200              ; host name for DNS (64)
TCPPAR   equ #9240              ; TCP_OPEN parameter block (13)
FCB      equ #9260              ; DOS FCB (37)
CFGTEXT  equ #9300              ; PICOTERM.CFG text (up to 1 KB + NUL)
CFG_MAX  equ 1024
TPA_NEED equ #9800              ; plus the stack DOS gives us

    org #100
start:
    jp main

    include "msx.s"
    include "screen.s"
    include "term.s"
    include "telnet.s"
    include "unapi.s"
    include "uart.s"
    include "session.s"
    include "ui.s"
    include "config.s"
    include "data.s"
    include "font_ext.s"
code_end:
    assert code_end<=CLASS
    print "PICOTERM code ends at ",{hex}code_end
    SAVE 'PICOTERM.COM',#100,code_end-#100
