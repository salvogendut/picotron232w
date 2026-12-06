; PICOTERM - 80-column Telnet and RS232 terminal for PICOTRON/232/W
; Amstrad CPC 464/664/6128, screen mode 2. Assemble with RASM:
;     rasm picoterm.s -o picoterm
; The build script (../build.py) generates font_ext.s, assembles and packages.

; ---------------------------------------------------------------- firmware
KM_WAIT_CHAR     equ #BB06
KM_READ_CHAR     equ #BB09
KM_SET_TRANSLATE equ #BB27
KM_GET_TRANSLATE equ #BB2A
KM_SET_SHIFT     equ #BB2D
KM_GET_SHIFT     equ #BB30
KM_DISARM_BREAK  equ #BB48
TXT_GET_MATRIX   equ #BBA5
SCR_SET_OFFSET   equ #BC05
SCR_SET_MODE     equ #BC0E
SCR_SET_INK      equ #BC32
SCR_SET_BORDER   equ #BC38
SOUND_QUEUE      equ #BCAA
KL_TIME_PLEASE   equ #BD0D
KL_L_ROM_ENABLE  equ #B906
KL_ROM_RESTORE   equ #B90C

; ------------------------------------------------------------------- board
PORT_DATA  equ #FBD0          ; read: received byte, write: byte to send
PORT_CTRL  equ #FBD1          ; read: 1 empty / #FF data, write: command
CTRL_RS232 equ 32
CTRL_WIFI  equ 33

; ---------------------------------------------- work areas (page aligned)
CLASS    equ #8000            ; character class: 0 = draw in the fast path
FONT     equ #8100            ; 8 glyph planes in Gray-code scanline order
CRCHI    equ #8900            ; CRC-16/CCITT-FALSE table, high bytes
CRCLO    equ #8A00            ; and low bytes
ROW80    equ #8B00            ; 26 words: row*80, rows 0-25
RXA      equ #8C00            ; frame buffer for TCP data (768 bytes)
RXB      equ #8F00            ; frame buffer for other replies (768 bytes)
TXBUF    equ #9200            ; bytes waiting to be sent (256)
SAVEROW  equ #9300            ; row hidden by the session menu (640)
TMPROW   equ #9580            ; one scanline of a text row (80)
WORK_END equ #9600

    org #4000
start:
    jp main

; Configuration block. The BASIC loader POKEs it from PICOTERM.CFG before
; CALL &4000 and writes it back when cfg_action asks (see README). Values
; out of range are replaced by the defaults at start-up (check_config).
cfg_magic:   defb "PT",1      ; &4003
cfg_emul:    defb 0           ; &4006 EMUL    0 ANSI, 1 ASCII
cfg_echo:    defb 0           ; &4007 ECHO    0 auto, 1 on, 2 off
cfg_return:  defb 0           ; &4008 RETURN  0 auto, 1 CR, 2 CR+LF
cfg_bksp:    defb 0           ; &4009 DEL     0 sends 127, 1 sends 8
cfg_baud:    defb 2           ; &400A BAUD    0 300 1 2400 2 9600 3 19200
                              ;               4 38400 5 57600 6 115200 7 31250
cfg_theme:   defb 0           ; &400B THEME   0 white 1 green 2 amber
                              ;               3 CPC blue 4 paper 5 custom
cfg_pacing:  defb 0           ; &400C PACING  0 auto, 1 safe, 2 fast, 3 turbo
cfg_telnet:  defb 1           ; &400D TELNET  1 Telnet protocol, 0 raw TCP
cfg_pen:     defb 26          ; &400E PEN     text colour 0-26 (firmware
cfg_paper:   defb 0           ; &400F PAPER   background   numbers, as INK)
cfg_border:  defb 0           ; &4010 BORDER
cfg_link:    defb 0           ; &4011 LINK    0 Wi-Fi (TCP/Telnet), 1 RS232
cfg_flow:    defb 0           ; &4012 FLOW    RS232: 0 none, 1 XON/XOFF
cfg_action:  defb 0           ; &4013 0 start; 1 PICOTERM asks BASIC to save;
                              ;       BASIC answers 3 saved, 2 not saved
cfg_host:    defs 64,0        ; &4014 HOST    host[:port], NUL-terminated
CFG_COUNT equ cfg_action-cfg_emul       ; numeric settings, in file order
host_buf  equ cfg_host                  ; the last host is a setting too
    assert cfg_emul==#4006
    assert cfg_border==#4010
    assert cfg_action==#4013
    assert cfg_host==#4014

    include "screen.s"
    include "term.s"
    include "net.s"
    include "telnet.s"
    include "session.s"
    include "ui.s"
    include "data.s"
    include "font_ext.s"
code_end:
    assert code_end<=CLASS
    print "PICOTERM code ends at ",{hex}code_end
    SAVE 'PICOTERM.BIN',#4000,code_end-#4000,AMSDOS
