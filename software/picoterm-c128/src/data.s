; data.s - settings, variables, tables and text.

; ----------------------------------------------------------------- settings
; In PICOTERM.CFG order (config.s). Values out of range are replaced by the
; defaults at start-up (check_config, with cfg_limits).
cfg_emul:    defb 0             ; EMUL    0 ANSI, 1 ASCII
cfg_echo:    defb 0             ; ECHO    0 auto, 1 on, 2 off
cfg_return:  defb 0             ; RETURN  0 auto, 1 CR, 2 CR+LF
cfg_bksp:    defb 0             ; DEL     DEL key sends 0: 127, 1: 8
cfg_baud:    defb 4             ; BAUD    0 300 1 1200 2 2400 3 4800 4 9600
                                ;         5 19200 6 38400 7 57600 8 115200
                                ;         9 230400
cfg_theme:   defb 0             ; THEME   0 white 1 green 2 amber 3 blue
                                ;         4 paper 5 custom (PEN and PAPER)
cfg_telnet:  defb 1             ; TELNET  1 Telnet protocol, 0 raw TCP
cfg_pen:     defb 15            ; PEN     text colour 0-15 (VDC colours)
cfg_paper:   defb 0             ; PAPER   background colour 0-15
cfg_link:    defb 0             ; LINK    0 Wi-Fi modem, 1 RS232 (DB9)
cfg_flow:    defb 0             ; FLOW    RS232: 0 none, 1 XON/XOFF, 2 RTS/CTS
cfg_port:    defb 0             ; PORT    card at 0: DE00h, 1: DF00h
CFG_COUNT equ $-cfg_emul
host_buf:    defs 64,0          ; HOST    host[:port], NUL-terminated

; check_config: number of values and default, per setting in block order
cfg_limits:  defb 2,0, 3,0, 3,0, 2,0, 10,4, 6,0, 2,1, 16,15, 16,0, 2,0, 3,0, 2,0
    assert $-cfg_limits==CFG_COUNT*2

cfg_file:    defb "PICOTERMCFG"
cfg_names:
    defb "EMUL",0
    defw cfg_emul
    defb "ECHO",0
    defw cfg_echo
    defb "RETURN",0
    defw cfg_return
    defb "DEL",0
    defw cfg_bksp
    defb "BAUD",0
    defw cfg_baud
    defb "THEME",0
    defw cfg_theme
    defb "TELNET",0
    defw cfg_telnet
    defb "PEN",0
    defw cfg_pen
    defb "PAPER",0
    defw cfg_paper
    defb "LINK",0
    defw cfg_link
    defb "FLOW",0
    defw cfg_flow
    defb "PORT",0
    defw cfg_port
    defb "HOST",0
    defw host_buf
    defb 0

; Themes: text, background (VDC colours)
theme_table: defb 15,0, 5,0, 12,0, 15,2, 0,15

; ---------------------------------------------------------------- variables
exit_sp:     defw 0
sys_taken:   defb 0
screen_on:   defb 0
c_drawn:     defb 0
fill_sp:     defw 0
all_dirty:   defb 0
sc_count:    defb 0
soft_de:     defw #FFFF          ; region of this pass's soft scrolls, all dirty
v_text:      defw 0             ; CP/M's VDC layout, read at start
v_attr:      defw #0800
v_chars:     defw #2000
v_font:      defw #3000         ; the set CP/M shows (attribute bit 7)
v_r10:       defb 0
v_r11:       defb 0
v_r14:       defb 0
v_r15:       defb 0
v_r24:       defb 0
v_r26:       defb 0
cp_src:      defw 0
cp_dst:      defw 0
cp_len:      defw 0
fr_off:      defw 0
fr_len:      defb 0
fr_col:      defb 0
fr_row:      defb 0
caps:        defb 0
cbm_prev:    defb 0
rep_key:     defb #FF
kl_count:       defb 1          ; key_latch scans when this reaches 0
rep_due:     defb 0
frames:      defb 0
last_line:   defw 0

; Terminal state; t_reset copies t_defaults over it.
t_state:
t_row:       defb 0
t_col:       defb 0
t_wrap:      defb 0
t_top:       defb 0
t_bot:       defb TROWS-1
t_sgr:       defb 0             ; bit 0 underline, 1 reverse, 2 bold, 3 blink
t_bg:        defb 9             ; ANSI background, 9 = default
t_fg:        defb #FF           ; ANSI foreground 0-15, FFh = the theme's
t_g0:        defb 0             ; 1 = DEC Special Graphics
t_g1:        defb 0
t_gl:        defb 0             ; 0 = G0 invoked, 1 = G1
t_awm:       defb 1             ; autowrap
t_curs:      defb 1             ; cursor visible
t_appk:      defb 0             ; application cursor keys
t_state_len equ $-t_state
t_defaults:  defb 0,0,0,0,TROWS-1,0,9,#FF,0,0,0,1,1,0
    assert $-t_defaults==t_state_len

t_mode:      defb #8F           ; VDC attribute of new text
t_fill:      defb #8F           ; VDC attribute of erased cells
t_emul:      defb 0             ; 0 ANSI, 1 ASCII
t_endp1:     defw 0
sv_row:      defb 0
sv_col:      defb 0
sv_attr:     defs 6,0           ; t_sgr..t_gl for ESC 7 / ESC 8
p_state:     defb 0
p_priv:      defb 0
p_inter:     defb 0
p_n:         defb 0
p_val:       defs 8,0
rep_fn:      defw 0
fw_col:      defb 0
sh_n:        defb 0
sh_dir:      defb 0
sh_move:     defb 0

tn_state:    defb 0
tn_cmd:      defb 0
tn_local:    defb 0
tn_remote:   defb 0
tn_sbopt:    defb 0
tn_sblen:    defb 0
tn_sbbuf:    defs 4,0
tf_base:     defw 0
tf_rest:     defw 0
tf_after:    defw 0
tx_len:      defb 0
num_buf:     defs 8,0

sess_kind:   defb 0
sess_end:    defb 0
telnet_on:   defb 0
key_action:  defb 0
echo_len:    defb 0
echo_buf:    defs 64,0
xoff_sent:   defb 0
tx_held:     defb 0

ui_row:      defb 0
ui_col:      defb 0
ui_mode:     defb 0
ui_end:      defb 0
opt_dir:     defb 1
opt_note:    defw 0
le_buf:      defw 0
le_max:      defb 0
le_col:      defb 0
le_len:      defb 0
host_save:   defs 64,0
cfg_len:     defw 0

card_ok:     defb 0
card_link:   defb 0
acia_rate:   defb 0
acia_cmd:    defb 0
rx_live:     defb 0             ; 1 while rx_poll may take bytes into SPILL
spill_len:   defw 0
rx_quiet:    defb 0
rx_budget:   defw 0
net_port:    defw 23
NET_LINE_MAX equ 56
net_line:    defs NET_LINE_MAX+1,0
mr_limit:    defw 0
mr_t0:       defw 0
ml_limit:    defw 0
ml_t0:       defw 0
ml_ptr:      defw 0
ml_poll:     defb 0
fd_lead:     defb 0

; ------------------------------------------------------------------- tables
; 6551 control (internal clock, 8N1) per cfg_baud. The card's 6551 table is
; the SwiftLink's (a doubled crystal); 0 in the rate bits selects the
; Turbo232 enhanced speeds in register 7.
rate_ctrl:   defb #15,#17,#18,#1A,#1C,#1E,#1F,#10,#10,#10
rate_es:     defb 0,0,0,0,0,0,0,2,1,0
; Empty polls (about 30 us each) that count as a pause in the line: two
; character times, at most 255.
rate_quiet:  defb 255,255,255,140,70,35,18,12,6,3
; Bytes taken per pass: about 0.15 s of the line, at most what RXBUF holds
; beside a full SPILL.
rate_budget: defw 16,18,36,72,144,288,576,864,1728,3072
    assert 3072+SPILL_MAX<=RX_MAX

; ANSI colours 0-15 -> VDC RGBI colours
ansi_fg:     defb 0,8,4,12,2,10,6,14, 1,9,5,13,3,11,7,15
ansi_bg      equ ansi_fg

arrow_finals:   defb 'A','B','D','C'
nav_keys:       defw msg_key_pgup,msg_key_pgdn,msg_key_home,msg_key_end

; Keyboard: one byte per matrix position (row * 8 + column); rows 0-7 are
; CIA1's, 8-10 the C128's extra lines. 0 = the key sends nothing.
key_mods:    defb 0,#80,0,0,0,0,#10,#24,0,0,#81   ; SHIFTs, CTRL, C=, ALT, NO SCROLL
key_plain:
    defb K_BS,#0D,K_RIGHT,0,K_F1,0,0,K_DOWN   ;  0: DEL RETURN CRSR-LR F7 F1 F3 F5 CRSR-UD
    defb '3','w','a','4','z','s','e',0   ;  1: 3 W A 4 Z S E LSHIFT
    defb '5','r','d','6','c','f','t','x'   ;  2: 5 R D 6 C F T X
    defb '7','y','g','8','b','h','u','v'   ;  3: 7 Y G 8 B H U V
    defb '9','i','j','0','m','k','o','n'   ;  4: 9 I J 0 M K O N
    defb '+','p','l','-','.',':','@',','   ;  5: + P L - . : @ ,
    defb #5C,'*',#3B,K_HOME,0,'=','^','/'   ;  6: pound * ; HOME RSHIFT = up-arrow /
    defb '1','_',0,'2',' ',0,'q',3   ;  7: 1 left-arrow CTRL 2 SPACE C= Q RUN/STOP
    defb K_SELECT,'8','5',9,'2','4','7','1'   ;  8: HELP KP8 KP5 TAB KP2 KP4 KP7 KP1
    defb #1B,'+','-',#0A,#0D,'6','9','3'   ;  9: ESC KP+ KP- LF ENTER KP6 KP9 KP3
    defb 0,'0','.',K_UP,K_DOWN,K_LEFT,K_RIGHT,0   ; 10: ALT KP0 KP. UP DOWN LEFT RIGHT NO-SCROLL
    assert $-key_plain==88
key_shift:
    defb K_INS,#0D,K_LEFT,0,K_F1,0,0,K_UP   ;  0: DEL RETURN CRSR-LR F7 F1 F3 F5 CRSR-UD
    defb '#','W','A','$','Z','S','E',0   ;  1: 3 W A 4 Z S E LSHIFT
    defb '%','R','D','&','C','F','T','X'   ;  2: 5 R D 6 C F T X
    defb #27,'Y','G','(','B','H','U','V'   ;  3: 7 Y G 8 B H U V
    defb ')','I','J','0','M','K','O','N'   ;  4: 9 I J 0 M K O N
    defb '{','P','L','}','>','[','`','<'   ;  5: + P L - . : @ ,
    defb '|','~',']',K_END,0,'=','|','?'   ;  6: pound * ; HOME RSHIFT = up-arrow /
    defb '!','_',0,#22,' ',0,'Q',3   ;  7: 1 left-arrow CTRL 2 SPACE C= Q RUN/STOP
    defb K_SELECT,'8','5',9,'2','4','7','1'   ;  8: HELP KP8 KP5 TAB KP2 KP4 KP7 KP1
    defb #1B,'+','-',#0A,#0D,'6','9','3'   ;  9: ESC KP+ KP- LF ENTER KP6 KP9 KP3
    defb 0,'0','.',K_PGUP,K_PGDN,K_HOME,K_END,0   ; 10: ALT KP0 KP. UP DOWN LEFT RIGHT NO-SCROLL
    assert $-key_shift==88
key_ctrl:
    defb K_DEL,#0D,K_RIGHT,0,K_F1,0,0,K_DOWN   ;  0: DEL RETURN CRSR-LR F7 F1 F3 F5 CRSR-UD
    defb '3',#17,1,'4',#1A,#13,5,0   ;  1: 3 W A 4 Z S E LSHIFT
    defb '5',#12,4,'6',3,6,#14,#18   ;  2: 5 R D 6 C F T X
    defb '7',#19,7,'8',2,8,#15,#16   ;  3: 7 Y G 8 B H U V
    defb '9',9,#0A,'0',#0D,#0B,#0F,#0E   ;  4: 9 I J 0 M K O N
    defb '+',#10,#0C,'-','.',#1B,0,','   ;  5: + P L - . : @ ,
    defb #1C,'*',#1D,K_HOME,0,'=',#1E,'/'   ;  6: pound * ; HOME RSHIFT = up-arrow /
    defb '1',#1F,0,'2',' ',0,#11,3   ;  7: 1 left-arrow CTRL 2 SPACE C= Q RUN/STOP
    defb K_SELECT,'8','5',9,'2','4','7','1'   ;  8: HELP KP8 KP5 TAB KP2 KP4 KP7 KP1
    defb #1B,'+','-',#0A,#0D,'6','9','3'   ;  9: ESC KP+ KP- LF ENTER KP6 KP9 KP3
    defb 0,'0','.',K_UP,K_DOWN,K_LEFT,K_RIGHT,0   ; 10: ALT KP0 KP. UP DOWN LEFT RIGHT NO-SCROLL
    assert $-key_ctrl==88

menu_keys:
    defb 'C'
    defw act_connect
    defb 'S'
    defw act_refresh
    defb 'Q'
    defw act_quit
    defb 'O'
    defw act_options
    defb 0

opt_keys:
    defb 'M'
    defw act_link
    defb 'X'
    defw act_telnet
    defb 'A'
    defw act_host
    defb 'B'
    defw act_baud
    defb 'Y'
    defw act_flow
    defb 'U'
    defw act_port
    defb 'E'
    defw act_emul
    defb 'L'
    defw act_echo
    defb 'N'
    defw act_return
    defb 'K'
    defw act_bksp
    defb 'I'
    defw act_theme
    defb 'F'
    defw act_pen
    defb 'G'
    defw act_paper
    defb 'W'
    defw act_save
    defb 0

; Configuration page: row, column, setting, names
OPT_COL equ 22
opt_layout:
    defb 3,OPT_COL
    defw cfg_link,names_link
    defb 4,OPT_COL
    defw cfg_port,names_port
    defb 10,OPT_COL
    defw cfg_emul,names_emul
    defb 11,OPT_COL
    defw cfg_echo,names_echo
    defb 12,OPT_COL
    defw cfg_return,names_return
    defb 13,OPT_COL
    defw cfg_bksp,names_bksp
    defb 16,OPT_COL
    defw cfg_theme,names_theme
    defb 0
opt_tcp_layout:
    defb 5,OPT_COL
    defw cfg_telnet,names_telnet
    defb 0
opt_serial_layout:
    defb 5,OPT_COL
    defw cfg_baud,names_baud
    defb 6,OPT_COL
    defw cfg_flow,names_flow
    defb 0

csi_table:                      ; finals 40h-7Eh
    defw csi_ich     ; @
    defw csi_cuu     ; A
    defw csi_cud     ; B
    defw csi_cuf     ; C
    defw csi_cub     ; D
    defw csi_cnl     ; E
    defw csi_cpl     ; F
    defw csi_cha     ; G
    defw csi_cup     ; H
    defw csi_none    ; I
    defw csi_ed      ; J
    defw csi_el      ; K
    defw csi_il      ; L
    defw csi_dl      ; M
    defw csi_none    ; N
    defw csi_none    ; O
    defw csi_dch     ; P
    defw csi_none    ; Q
    defw csi_none    ; R
    defw csi_su      ; S
    defw csi_sd      ; T
    defw csi_none    ; U
    defw csi_none    ; V
    defw csi_none    ; W
    defw csi_ech     ; X
    defw csi_none    ; Y
    defw csi_none    ; Z
    defw csi_none    ; [
    defw csi_none    ; \
    defw csi_none    ; ]
    defw csi_none    ; ^
    defw csi_none    ; _
    defw csi_cha     ; `
    defw csi_cuf     ; a
    defw csi_none    ; b
    defw csi_da      ; c
    defw csi_vpa     ; d
    defw csi_cud     ; e
    defw csi_cup     ; f
    defw csi_none    ; g
    defw csi_none    ; h
    defw csi_none    ; i
    defw csi_none    ; j
    defw csi_none    ; k
    defw csi_none    ; l
    defw csi_sgr     ; m
    defw csi_dsr     ; n
    defw csi_none    ; o
    defw csi_none    ; p
    defw csi_none    ; q
    defw csi_stbm    ; r
    defw csi_scosc   ; s
    defw csi_none    ; t
    defw csi_scorc   ; u
    defw csi_none    ; v
    defw csi_none    ; w
    defw csi_none    ; x
    defw csi_none    ; y
    defw csi_none    ; z
    defw csi_none    ; {
    defw csi_none    ; |
    defw csi_none    ; }
    defw csi_none    ; ~

dec_map:                        ; DEC Special Graphics 5Fh-7Eh -> CP437
    defb #20,#FE,#B1,#F9,#F9,#F9,#F9,#F8
    defb #F1,#F9,#F9,#D9,#BF,#DA,#C0,#C5
    defb #C4,#C4,#C4,#C4,#5F,#C3,#B4,#C1
    defb #C2,#B3,#F3,#F2,#E3,#23,#9C,#FA

; ---------------------------------------------------------------- names
names_emul:     defw n_ansi,n_ascii
names_echo:     defw n_auto,n_on,n_off
names_return:   defw n_auto,n_cr,n_crlf
names_bksp:     defw n_127,n_bs
names_telnet:   defw n_off,n_on
names_theme:    defw n_white,n_green,n_amber,n_blue,n_paper,n_custom
names_link:     defw n_modem,n_rs232
names_flow:     defw n_none,n_xonxoff,n_rtscts
names_flow_short: defw n_empty,n_xonxoff,n_rtscts
names_flow_line:  defw n_empty,n_flow_x,n_flow_r
names_port:     defw n_de00,n_df00
names_baud:
    repeat 10,b
    defw baud_names+(b-1)*7
    rend

n_ansi:    defb "ANSI",0
n_ascii:   defb "ASCII",0
n_auto:    defb "auto",0
n_on:      defb "on",0
n_off:     defb "off",0
n_cr:      defb "CR",0
n_crlf:    defb "CR+LF",0
n_127:     defb "127",0
n_bs:      defb "BS",0
n_white:   defb "white",0
n_green:   defb "green",0
n_amber:   defb "amber",0
n_blue:    defb "blue",0
n_paper:   defb "paper",0
n_custom:  defb "custom",0
n_modem:   defb "Wi-Fi modem",0
n_rs232:   defb "RS232 (DB9)",0
n_none:    defb "none",0
n_xonxoff: defb "XON/XOFF",0
n_rtscts:  defb "RTS/CTS",0
n_empty:   defb 0
n_flow_x:  defb ", XON/XOFF flow control",0
n_flow_r:  defb ", RTS/CTS flow control",0
n_de00:    defb "DE00h",0
n_df00:    defb "DF00h",0

; VDC colours 0-15
names_colour:
    defw k0,k1,k2,k3,k4,k5,k6,k7,k8,k9,k10,k11,k12,k13,k14,k15
k0:  defb "black",0
k1:  defb "dark grey",0
k2:  defb "dark blue",0
k3:  defb "light blue",0
k4:  defb "dark green",0
k5:  defb "light green",0
k6:  defb "dark cyan",0
k7:  defb "light cyan",0
k8:  defb "dark red",0
k9:  defb "light red",0
k10: defb "dark purple",0
k11: defb "light purple",0
k12: defb "dark yellow",0
k13: defb "light yellow",0
k14: defb "light grey",0
k15: defb "white",0

baud_names:                     ; 7 bytes each, index = cfg_baud
    defb "300",0,0,0,0
    defb "1200",0,0,0
    defb "2400",0,0,0
    defb "4800",0,0,0
    defb "9600",0,0,0
    defb "19200",0,0
    defb "38400",0,0
    defb "57600",0,0
    defb "115200",0
    defb "230400",0
    assert $-baud_names==10*7

; ---------------------------------------------------------------- modem
at_setup:  defb "ATE0V1Q0&C1&D2NET0",13,0     ; transparent: Telnet is ours
at_info:   defb "ATI1",13,0
at_dial:   defb "ATDT",0

RC_OK       equ 0
RC_CONNECT  equ 1
result_words:                   ; result code = position; prefixes match
    defb "OK",0
    defb "CONNECT",0
    defb "ERROR",0
    defb "NO CARRIER",0
    defb "BUSY",0
    defb "NO ANSWER",0
    defb "NO DIALTONE",0
    defb 0
dial_errors:
    defw msg_d_ok,msg_conn_fail,msg_d_error,msg_d_carrier,msg_refused,msg_open_time,msg_d_dialtone
msg_d_ok:       defb "The modem said OK instead of CONNECT.",0
msg_d_error:    defb "The modem refused the address (ERROR).",0
msg_d_carrier:  defb "Could not connect (NO CARRIER).",0
msg_d_dialtone: defb "The card is not on a Wi-Fi network (NO DIALTONE): see its README.",0

; ------------------------------------------------------------ protocol text
msg_naws:       defb IAC,SB,31,0,80,0,TROWS,IAC,SE
msg_naws_len equ $-msg_naws
msg_ttype_ansi: defb IAC,SB,24,0,"ANSI",IAC,SE
msg_ttype_len equ $-msg_ttype_ansi
msg_ttype_dumb: defb IAC,SB,24,0,"DUMB",IAC,SE
msg_dsr_ok:     defb 27,"[0n",0
msg_da:         defb 27,"[?1;0c",0
msg_key_delete: defb 27,"[3~",0
msg_key_insert: defb 27,"[2~",0
msg_key_pgup:   defb 27,"[5~",0
msg_key_pgdn:   defb 27,"[6~",0
msg_key_home:   defb 27,"[H",0
msg_key_end:    defb 27,"[F",0

; ------------------------------------------------------------ CP/M messages
msg_need_cpm3:  defb "PICOTERM-128 needs CP/M 3 (CP/M Plus) on a Commodore 128.",13,10,0
msg_need_tpa:   defb "Not enough memory: PICOTERM-128 needs a TPA up to B000h.",13,10,0
msg_need_c128:  defb "PICOTERM-128 needs the Commodore 128's 80-column (VDC) screen.",13,10,0

; ---------------------------------------------------------------- UI text
; ui_text codes: 1 highlight, 2 normal, 3 row col move, 4 count char repeat
msg_menu_frame:
    defb 3,0,0,1,4,80,' '
    defb 3,0,1,"PICOTERM-128 1.0"
    defb 3,0,30,"Telnet and RS232 terminal for PICOTRON/232/W C128"
    defb 2,0
msg_footer:
    defb " In a session: F1 or HELP menu bar, SHIFT+arrow keys PgUp/PgDn/Home/End",0
msg_menu_body:
    defb 3,7,2,"S  Refresh status"
    defb 3,8,2,"O  Configuration and colours"
    defb 3,9,2,"Q  Quit to CP/M"
    defb 0
msg_menu_tcp:
    defb 3,6,2,"C  Connect to a host (Telnet or raw TCP)"
    defb 3,19,2,"Last host: ",0
msg_menu_serial:
    defb 3,6,2,"C  Open the RS232 terminal"
    defb 3,19,2,"RS232 line: ",0
msg_line_8n1:   defb " baud, 8N1",0
msg_st_card:    defb 3,2,2,"Card     PICOTRON/232/W at ",0
msg_st_net:     defb 3,3,2,"Wi-Fi    ",0
msg_card_ok:    defb ": found",0
msg_card_none:  defb ": not found",0
msg_no_wifi:    defb "no Wi-Fi Pico on the card (RS232 only)",0
msg_no_modem:   defb "the card's modem does not answer",0

msg_opt_body:
    defb 3,2,2,1," Connection ",2
    defb 3,3,2,"M  Connect via"
    defb 3,4,2,"U  Card at"
    defb 3,9,2,1," Terminal ",2
    defb 3,10,2,"E  Emulation"
    defb 3,11,2,"L  Local echo"
    defb 3,12,2,"N  Return sends"
    defb 3,13,2,"K  DEL sends"
    defb 3,15,2,1," Colours ",2
    defb 3,16,2,"I  Theme"
    defb 3,17,2,"F  Text"
    defb 3,18,2,"G  Background"
    defb 3,21,2,"W  Save settings to PICOTERM.CFG"
    defb 3,21,42,"ESC  Back to the main menu"
    defb 3,22,2,"A letter steps forward, SHIFT and the letter steps back."
    defb 0
msg_opt_tcp:
    defb 3,5,2,"X  Telnet protocol"
    defb 3,6,2,"A  Host / IP"
    defb 3,7,2,"   Wi-Fi",0
msg_opt_serial:
    defb 3,5,2,"B  Speed (baud)"
    defb 3,6,2,"Y  Flow control"
    defb 3,7,2,"   Format"
    defb 3,7,OPT_COL,"8N1",0
msg_no_host:    defb "(none: A sets the host C connects to)",0
msg_host_help:  defb "Host name or IP, optional :port (Telnet is 23). RETURN keeps, ESC cancels.",0
msg_saved:      defb "Settings saved to PICOTERM.CFG.",0
msg_save_fail:  defb "Could not save PICOTERM.CFG: check the disk.",0

msg_host_prompt: defb "  Host or IP[:port]: ",0
msg_connecting:  defb "Dialling... ESC cancels",0
msg_anykey:      defb "  Press a key.",0
msg_bad_port:    defb "Use host or host:port (port 1-65535).",0
msg_need_card:   defb "No PICOTRON/232/W card answers there (U on the O page picks DE00h/DF00h).",0
msg_no_wifi_pico: defb "This card has no Wi-Fi Pico: use RS232 (M on the O page).",0
msg_cancelled:   defb "Cancelled.",0
msg_open_time:   defb "The host did not answer.",0
msg_refused:     defb "Connection refused.",0
msg_conn_fail:   defb "Could not connect.",0

msg_s_pre:       defb 13,10,"*** ",0
msg_s_closed:    defb "Connection closed - press a key ***",0
msg_st_pre:      defb " PICOTERM-128  ",0
msg_st_telnet:   defb "Telnet ",0
msg_st_raw:      defb "TCP ",0
msg_st_rs232:    defb "RS232 ",0
msg_st_8n1:      defb " 8N1 ",0
msg_st_help:     defb 3,SROW,64," F1/HELP menu ",0
msg_bar_d:       defb " D hang up ",0
msg_bar_l:       defb " D leave ",0
msg_bar_echo:    defb " E echo:",0
msg_bar_ret:     defb "  N Return:",0
msg_bar_del:     defb "  B DEL:",0
msg_bar_mode:    defb "  M ",0
msg_bar_end:     defb "  F1/ESC back",0
