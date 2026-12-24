; data.s - settings, variables, tables and text.

; ----------------------------------------------------------------- settings
; In PICOTERM.CFG order (config.s). Values out of range are replaced by the
; defaults at start-up (check_config, with cfg_limits).
cfg_emul:    defb 0             ; EMUL    0 ANSI, 1 ASCII
cfg_echo:    defb 0             ; ECHO    0 auto, 1 on, 2 off
cfg_return:  defb 0             ; RETURN  0 auto, 1 CR, 2 CR+LF
cfg_bksp:    defb 0             ; DEL     BS key sends 0: 127, 1: 8
cfg_baud:    defb 4             ; BAUD    0 300 1 1200 2 2400 3 4800 4 9600
                                ;         5 19200 6 38400 7 57600 8 115200
cfg_theme:   defb 0             ; THEME   0 white 1 green 2 amber 3 MSX blue
                                ;         4 paper 5 custom (PEN and PAPER)
cfg_telnet:  defb 1             ; TELNET  1 Telnet protocol, 0 raw TCP
cfg_pen:     defb 15            ; PEN     text colour 1-15
cfg_paper:   defb 1             ; PAPER   background colour 1-15
cfg_link:    defb 0             ; LINK    0 TCP/IP UNAPI, 1 RS232
cfg_flow:    defb 0             ; FLOW    RS232: 0 none, 1 XON/XOFF, 2 RTS/CTS
cfg_port:    defb 0             ; PORT    16550 at 0: 80h, 1: 20h
CFG_COUNT equ $-cfg_emul
host_buf:    defs 64,0          ; HOST    host[:port], NUL-terminated

; check_config: number of values and default, per setting in block order
cfg_limits:  defb 2,0, 3,0, 3,0, 2,0, 9,4, 6,0, 2,1, 16,15, 16,1, 2,0, 3,0, 2,0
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

; Themes: text, background (MSX colours)
theme_table: defb 15,1, 3,1, 10,1, 15,4, 1,15

; ---------------------------------------------------------------- variables
exit_sp:     defw 0
dos2:        defb 0
sys_taken:   defb 0
f1_prev:     defb 0
bell_on:     defb 0
bell_end:    defw 0
screen_on:   defb 0
c_drawn:     defb 0
c_row:       defb 0
fl_blink:    defw 0
fill_sp:     defw 0
all_dirty:   defb 0

; Terminal state reset by t_reset from t_defaults (same order).
t_state:
t_row:       defb 0
t_col:       defb 0
t_wrap:      defb 0
t_top:       defb 0
t_bot:       defb 24
t_sgr:       defb 0             ; bit 0 underline, 1 reverse, 2 bold
t_bg:        defb 9             ; ANSI background, 9 = default
t_g0:        defb 0             ; 1 = DEC Special Graphics
t_g1:        defb 0
t_gl:        defb 0             ; 0 = G0 invoked, 1 = G1
t_awm:       defb 1             ; autowrap
t_curs:      defb 1             ; cursor visible
t_appk:      defb 0             ; application cursor keys
t_state_len equ $-t_state
t_defaults:  defb 0,0,0,0,24,0,9,0,0,0,1,1,0
    assert $-t_defaults==t_state_len

t_mode:      defb 0             ; highlight of new text: 0 or FFh
t_fill:      defb 0             ; highlight of erased cells: 0 or FFh
t_emul:      defb 0             ; 0 ANSI, 1 ASCII
t_endp1:     defw 0
sv_row:      defb 0
sv_col:      defb 0
sv_attr:     defs 5,0           ; t_sgr..t_gl for ESC 7 / ESC 8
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
state_at:    defw 0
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

UN_NAME_MAX equ 40
un_kind:     defb 0
un_count:    defb 0
un_seg:      defb 0             ; IYl for CALL_MAP
un_slot:     defb 0             ; IYh for CALSLT and CALL_MAP
un_entry:    defw 0
un_ver:      defw 0
un_name:     defs UN_NAME_MAX+1,0
net_state:   defb #FF
net_ip:      defs 4,0
net_port:    defw 23
net_conn:    defb 0
net_open_f:  defb 0
net_t0:      defw 0
send_flags:  defb 1

ur_data:       defb #80
ur_mcr:       defb #84
ur_lsr:       defb #85
ur_msr:       defb #86
ur_mcr_now:   defb 0
uart_ok:     defb 0
rs_pass:     defb 0

fnk_save:    defs 160,0

; ------------------------------------------------------------------- tables
un_ident:       defb "TCP/IP",0
baud_div:       defw 384,96,48,24,12,6,3,2,1
arrow_finals:   defb 'A','B','D','C'
nav_keys:       defw msg_key_pgup,msg_key_pgdn,msg_key_home,msg_key_end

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
    defb 4,OPT_COL
    defw cfg_telnet,names_telnet
    defb 0
opt_serial_layout:
    defb 4,OPT_COL
    defw cfg_baud,names_baud
    defb 5,OPT_COL
    defw cfg_flow,names_flow
    defb 6,OPT_COL
    defw cfg_port,names_port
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
names_theme:    defw n_white,n_green,n_amber,n_msx,n_paper,n_custom
names_link:     defw n_tcpip,n_rs232
names_flow:     defw n_none,n_xonxoff,n_rtscts
names_flow_short: defw n_empty,n_xonxoff,n_rtscts
names_flow_line:  defw n_empty,n_flow_x,n_flow_r
names_port:     defw n_80h,n_20h
names_net:      defw n_closed,n_opening,n_open,n_closing,n_unknown
names_baud:
    repeat 9,b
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
n_msx:     defb "MSX blue",0
n_paper:   defb "paper",0
n_custom:  defb "custom",0
n_tcpip:   defb "TCP/IP (UNAPI)",0
n_rs232:   defb "RS232",0
n_none:    defb "none",0
n_xonxoff: defb "XON/XOFF",0
n_rtscts:  defb "RTS/CTS",0
n_empty:   defb 0
n_flow_x:  defb ", XON/XOFF flow control",0
n_flow_r:  defb ", RTS/CTS flow control",0
n_80h:     defb "80h",0
n_20h:     defb "20h",0
n_closed:  defb "network closed",0
n_opening: defb "network opening",0
n_open:    defb "network open",0
n_closing: defb "network closing",0
n_unknown: defb "network state unknown",0

; MSX colour names, 0-15 (the numbers COLOR uses)
names_colour:
    defw k0,k1,k2,k3,k4,k5,k6,k7,k8,k9,k10,k11,k12,k13,k14,k15
k0:  defb "transparent",0
k1:  defb "black",0
k2:  defb "medium green",0
k3:  defb "light green",0
k4:  defb "dark blue",0
k5:  defb "light blue",0
k6:  defb "dark red",0
k7:  defb "cyan",0
k8:  defb "medium red",0
k9:  defb "light red",0
k10: defb "dark yellow",0
k11: defb "light yellow",0
k12: defb "dark green",0
k13: defb "magenta",0
k14: defb "grey",0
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
    assert $-baud_names==9*7

; UNAPI error codes 0-15 (0 stands for any code past 15)
UN_ERR_COUNT equ 16
unapi_errors:
    defw e_unknown,e_notimp,e_nonet,e_nodata,e_param,e_query,e_ip,e_nodns
    defw e_dns,e_noconn,e_exists,e_closed,e_state,e_buffer,e_large,e_oper
e_unknown: defb "Unknown TCP/IP UNAPI error.",0
e_notimp:  defb "Not supported by this TCP/IP implementation.",0
e_nonet:   defb "No network connection.",0
e_nodata:  defb "No data.",0
e_param:   defb "Invalid parameter.",0
e_query:   defb "A host name query is already running.",0
e_ip:      defb "Invalid IP address.",0
e_nodns:   defb "No DNS server is configured.",0
e_dns:     defb "DNS error.",0
e_noconn:  defb "No free TCP connections.",0
e_exists:  defb "The connection already exists.",0
e_closed:  defb "The connection is closed.",0
e_state:   defb "The connection is in the wrong state.",0
e_buffer:  defb "The output buffer is full.",0
e_large:   defb "Datagram too large.",0
e_oper:    defb "Invalid operation.",0

; ------------------------------------------------------------ protocol text
msg_naws:       defb IAC,SB,31,0,80,0,25,IAC,SE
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

; ------------------------------------------------------------ DOS messages
msg_need_msx2:  defb "PICOTERM needs an MSX2 or later (80 columns).",13,10,0
msg_need_tpa:   defb "Not enough memory: PICOTERM needs a TPA up to 9A00h.",13,10,0

; ---------------------------------------------------------------- UI text
; ui_text codes: 1 highlight, 2 normal, 3 row col move, 4 count char repeat
msg_menu_frame:
    defb 3,0,0,1,4,80,' '
    defb 3,0,1,"PICOTERM MSX 1.0"
    defb 3,0,35,"Telnet and RS232 terminal for PICOTRON/232/W"
    defb 2,0
msg_footer:
    defb " In a session: F1 or SELECT menu bar, SHIFT+cursor PgUp/PgDn/Home/End",0
msg_menu_body:
    defb 3,7,2,"S  Refresh status"
    defb 3,8,2,"O  Configuration and colours"
    defb 3,9,2,"Q  Quit to MSX-DOS"
    defb 0
msg_menu_tcp:
    defb 3,6,2,"C  Connect to a host (Telnet or raw TCP)"
    defb 3,19,2,"Last host: ",0
msg_menu_serial:
    defb 3,6,2,"C  Open the RS232 terminal"
    defb 3,19,2,"RS232 line: ",0
msg_line_8n1:   defb " baud, 8N1",0
msg_st_net:     defb 3,2,2,"Network  ",0
msg_st_serial:  defb 3,3,2,"Serial   16550 at port ",0
msg_uart_ok:    defb ": found",0
msg_uart_none:  defb ": not found",0
msg_no_unapi:   defb "no TCP/IP UNAPI implementation found",0
msg_sep:        defb "  ",0
msg_ip:         defb "  IP ",0

msg_opt_body:
    defb 3,2,2,1," Connection ",2
    defb 3,3,2,"M  Connect via"
    defb 3,9,2,1," Terminal ",2
    defb 3,10,2,"E  Emulation"
    defb 3,11,2,"L  Local echo"
    defb 3,12,2,"N  Return sends"
    defb 3,13,2,"K  BS sends"
    defb 3,15,2,1," Colours ",2
    defb 3,16,2,"I  Theme"
    defb 3,17,2,"F  Text"
    defb 3,18,2,"G  Background"
    defb 3,21,2,"W  Save settings to PICOTERM.CFG"
    defb 3,21,42,"ESC  Back to the main menu"
    defb 3,22,2,"A letter steps forward, SHIFT and the letter steps back."
    defb 0
msg_opt_tcp:
    defb 3,4,2,"X  Telnet protocol"
    defb 3,5,2,"A  Host / IP"
    defb 3,6,2,"   Network",0
msg_opt_serial:
    defb 3,4,2,"B  Speed (baud)"
    defb 3,5,2,"Y  Flow control"
    defb 3,6,2,"U  16550 port"
    defb 3,7,2,"   Format"
    defb 3,7,OPT_COL,"8N1",0
msg_no_host:    defb "(none: A sets the host C connects to)",0
msg_host_help:  defb "Host name or IP, optional :port (Telnet is 23). Return keeps, ESC cancels.",0
msg_saved:      defb "Settings saved to PICOTERM.CFG.",0
msg_save_fail:  defb "Could not save PICOTERM.CFG: check the disk.",0

msg_host_prompt: defb "  Host or IP[:port]: ",0
msg_resolving:   defb "Looking up the host... ESC cancels",0
msg_connecting:  defb "Connecting... ESC cancels",0
msg_anykey:      defb "  Press a key.",0
msg_bad_port:    defb "Use host or host:port (port 1-65535).",0
msg_need_unapi:  defb "No TCP/IP UNAPI implementation: install one, then S refreshes.",0
msg_need_uart:   defb "No 16550 answers at that port (U on the O page picks it).",0
msg_cancelled:   defb "Cancelled.",0
msg_dns_fail:    defb "The host name could not be looked up.",0
msg_dns_name:    defb "Host name not found.",0
msg_dns_time:    defb "The DNS server did not answer.",0
msg_open_time:   defb "The host did not answer.",0
msg_refused:     defb "Connection refused.",0
msg_unreach:     defb "Host unreachable.",0
msg_conn_fail:   defb "Could not connect.",0

msg_s_pre:       defb 13,10,"*** ",0
msg_s_closed:    defb "Connection closed - press a key ***",0
msg_s_lost:      defb "Connection lost - press a key ***",0
msg_st_pre:      defb " PICOTERM  ",0
msg_st_telnet:   defb "Telnet ",0
msg_st_raw:      defb "TCP ",0
msg_st_rs232:    defb "RS232 ",0
msg_st_8n1:      defb " 8N1 ",0
msg_st_help:     defb 3,25,64," F1/SELECT menu ",0
msg_bar_d:       defb " D hang up ",0
msg_bar_l:       defb " D leave ",0
msg_bar_echo:    defb " E echo:",0
msg_bar_ret:     defb "  N Return:",0
msg_bar_del:     defb "  B BS:",0
msg_bar_mode:    defb "  M ",0
msg_bar_end:     defb "  F1/ESC back",0
