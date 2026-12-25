; PICOTERM-128 - 80-column Telnet and RS232 terminal for PICOTRON/232/W C128
; Commodore 128 CP/M 3 (Z80), VDC 80-column display. Assemble with RASM:
;     rasm picoterm.s
; The build script (../build.py) generates font_ext.s, assembles and makes
; the CP/M data disk.
;
; The cartridge's 6551 (SwiftLink/Turbo232 compatible, at DE00h or DF00h)
; reaches either its DB9 or its Wi-Fi Hayes modem, chosen through the
; card's link register. PICOTERM polls the 6551 with interrupts off: the
; card queues received bytes (4 KB from the DB9, 8 KB from the modem) and
; hands over the next one only after the last has been read, so nothing
; is lost while the screen is being updated. A genuine SwiftLink has no
; such queue; PICOTERM-128 is written for the PICOTRON card.

BDOS    equ #0005
TPATOP  equ #0006               ; BDOS entry: first byte above the TPA
LOADDRV  equ #0050              ; CP/M 3: drive PICOTERM.COM came from

; Z80 I/O ports (the C128's I/O block, addressed with BC)
VDC_REG  equ #D600              ; write: register number; read: status
VDC_DATA equ #D601
CIA1     equ #DC00
VIC      equ #D000
SID      equ #D400

; ---------------------------------------------- work areas (page aligned)
CLASS    equ #6000              ; character class: 0 = draw in the fast path
ROWPAGE  equ #61                ; rows 0-24: page ROWPAGE+r at first, 256 bytes:
ROWS     equ ROWPAGE*256        ; 80 characters, then 80 VDC attributes at +128
ROW_ATTR equ 128
ROW_MIX  equ 80                 ; in each row page: 0 when its 80 attributes are one
TROWS    equ 24                 ; terminal rows 0-23; row 24 is the status bar
SROW     equ 24
rowptr   equ #7A00              ; 25 bytes: row -> page of its buffer
keymat   equ #7A40              ; 11 bytes: keyboard matrix, 1 = pressed
keyprev  equ #7A50              ; 11 bytes: the previous scan
keylatch equ #7A60              ; 11 bytes: keys seen down during screen work
dmin     equ #7A80              ; 25 bytes: first dirty column, FFh = clean
dmax     equ #7AC0              ; 25 bytes: last dirty column (dmin + 40h)
SCRSAVE  equ #7B00              ; 4000 bytes: CP/M's screen and attributes
FONTSAVE equ #8B00              ; 2048 bytes: CP/M's glyphs 128-255 (set 2)

RXBUF    equ #9300              ; received data, NUL-terminated (4096 + 1)
RX_MAX   equ 4096
SPILL    equ #A400              ; bytes read while the screen was busy (1024)
SPILL_MAX equ 1024
TXBUF    equ #A800              ; bytes waiting to be sent (256)
HOSTZ    equ #A900              ; host name for ATDT (64)
LINEBUF  equ #A940              ; one modem result line (80)
FCB      equ #A9A0              ; CP/M FCB (36)
CFGTEXT  equ #AA00              ; PICOTERM.CFG text (up to 1 KB + a record)
CFG_MAX  equ 1024
STACK    equ #AF00              ; PICOTERM's own stack grows down from here
TPA_NEED equ #AF00

    org #100
start:
    jp main

    include "c128.s"
    include "screen.s"
    include "term.s"
    include "telnet.s"
    include "acia.s"
    include "modem.s"
    include "session.s"
    include "ui.s"
    include "config.s"
    include "data.s"
    include "font_ext.s"
code_end:
    assert code_end<=CLASS
    print "PICOTERM-128 code ends at ",{hex}code_end
    SAVE 'PICOTERM.COM',#100,code_end-#100
