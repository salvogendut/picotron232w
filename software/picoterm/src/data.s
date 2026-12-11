; data.s - variables, tables and text.

; ---------------------------------------------------------------- variables
exit_sp:     defw 0
save_sp:     defw 0
saved_clr:   defb 0
rom_state:   defb 0
scr_offset:  defw 0
c_drawn:     defb 0
c_addr:      defw 0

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

t_mode:      defb 0             ; bit 0 reverse, bit 1 underline
t_fill:      defb 0             ; erase byte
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
sh_n:        defb 0
sh_dir:      defb 0
sh_move:     defb 0

pace_n:      defb 55
burst:       defb 0
profile:     defb 0
cal_try:     defb 0
pn_seq:      defb 0
pn_ch:       defb 0
pn_chan:     defb 0
pn_cancel:   defb 0
pw_seq:      defb 0
rx_buf:      defw RXB
rx_limit:    defb hi(RXB)+3
rx_len:      defw 0
deadline:    defw 0
ev_flags:    defb 0
err_count:   defw 0
err_run:     defb 0
good_run:    defb 0
pr_op:       defb 0
pr_ptr:      defw 0
pr_len:      defw 0
pr_tmo:      defw 0
pr_tries:    defb 0
pr_once:     defb 0
join_start:  defw 0
join_profile: defb 0
join_secs:   defb 0
tx_hdr:      defs 6,0
tx_crc:      defw 0
board_ok:    defb 0
hello_info:  defs 26,0          ; major minor maxpayload16 chans listeners feat32 name
wifi_info:   defs 28,0          ; status connected rssi32 ip4 gw4 mask4 dns4 mac6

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
sess_fail:   defb 0
telnet_on:   defb 0
recv_seq:    defb 0
rx_n:        defw 0
key_action:  defb 0
echo_len:    defb 0
echo_buf:    defs 64,0
speed_got:   defs 8,0

ui_row:      defb 0
ui_col:      defb 0
ui_mode:     defb 0
ui_end:      defb 0
opt_dir:     defb 1
xoff_sent:   defb 0
tx_held:     defb 0
opt_note:    defw 0
le_buf:      defw 0
le_max:      defb 0
le_col:      defb 0
le_len:      defb 0
open_buf:    defs 72,0
open_len:    defw 0

; ------------------------------------------------------------------- tables
pace_table:     defb 55,10,3    ; safe, fast, turbo
plane_of_scan:  defb 0,1,3,2,7,6,4,5
recv_max:       defw 511
pow10:          defw 10000,1000,100,10,0
; Themes: paper, pen, border (firmware colour numbers)
colour_table:   defb 0,26,0, 0,18,0, 0,15,0, 1,24,1, 26,0,13
; check_config: number of values and default, per setting in block order
cfg_limits:     defb 2,0, 3,0, 3,0, 2,0, 8,2, 6,0, 4,0, 2,1, 27,26, 27,0, 27,0, 2,0, 2,0
; SOUND QUEUE block: channel A, no envelopes, ~1 kHz, volume 13, 60 ms
bel_sound:      defb 1,0,0
                defw 120
                defb 0,13
                defw 6
arrow_finals:   defb 'A','B','D','C'
nav_keys:       defw msg_key_pgup,msg_key_pgdn,msg_key_home,msg_key_end

menu_keys:
    defb 'C'
    defw act_connect
    defb 'R'
    defw act_rejoin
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
    defb 'Y'
    defw act_flow
    defb 'E'
    defw act_emul
    defb 'L'
    defw act_echo
    defb 'N'
    defw act_return
    defb 'K'
    defw act_bksp
    defb 'X'
    defw act_telnet
    defb 'B'
    defw act_baud
    defb 'P'
    defw act_pacing
    defb 'I'
    defw act_theme
    defb 'F'
    defw act_pen
    defb 'G'
    defw act_paper
    defb 'H'
    defw act_border
    defb 'W'
    defw act_save
    defb 'A'
    defw act_host
    defb 0

; Configuration page: row, column, setting, names
OPT_COL equ 22
opt_layout:
    defb 3,OPT_COL
    defw cfg_link,names_link
    defb 7,OPT_COL
    defw cfg_pacing,names_pacing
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
opt_wifi_layout:
    defb 4,OPT_COL
    defw cfg_telnet,names_telnet
    defb 0
opt_serial_layout:
    defb 4,OPT_COL
    defw cfg_baud,names_baud
    defb 5,OPT_COL
    defw cfg_flow,names_flow
    defb 0

csi_table:                      ; finals &40-&7E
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

dec_map:                        ; DEC Special Graphics &5F-&7E -> CP437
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
names_pacing:   defw n_auto,n_safe,n_fast,n_turbo
names_profile:  defw n_safe,n_fast,n_turbo
names_theme:    defw n_white,n_green,n_amber,n_cpc,n_paper,n_custom
names_link:     defw n_wifi,n_rs232
names_flow:     defw n_none,n_xonxoff
names_baud:     defw baud_names,baud_names+7,baud_names+14,baud_names+21
                defw baud_names+28,baud_names+35,baud_names+42,baud_names+49
names_status:   defw s_ok,s_frame,s_opcode,s_length,s_channel,s_slot,s_wifi
                defw s_connect,s_io,s_unsup,s_busy,s_arg,s_unknown

n_ansi:   defb "ANSI",0
n_ascii:  defb "ASCII",0
n_auto:   defb "auto",0
n_on:     defb "on",0
n_off:    defb "off",0
n_cr:     defb "CR",0
n_crlf:   defb "CR+LF",0
n_127:    defb "127",0
n_bs:     defb "BS",0
n_safe:   defb "safe",0
n_fast:   defb "fast",0
n_turbo:  defb "turbo",0
n_white:  defb "white",0
n_green:  defb "green",0
n_amber:  defb "amber",0
n_cpc:    defb "CPC blue",0
n_paper:  defb "paper",0
n_custom: defb "custom",0
n_wifi:   defb "Wi-Fi",0
n_rs232:  defb "RS232",0
n_none:   defb "none",0
n_xonxoff: defb "XON/XOFF",0
; Firmware colour names, 0-26 (the numbers INK and BORDER use)
names_ink:
    defw c0,c1,c2,c3,c4,c5,c6,c7,c8,c9,c10,c11,c12,c13
    defw c14,c15,c16,c17,c18,c19,c20,c21,c22,c23,c24,c25,c26
c0:  defb "black",0
c1:  defb "blue",0
c2:  defb "bright blue",0
c3:  defb "red",0
c4:  defb "magenta",0
c5:  defb "mauve",0
c6:  defb "bright red",0
c7:  defb "purple",0
c8:  defb "bright magenta",0
c9:  defb "green",0
c10: defb "cyan",0
c11: defb "sky blue",0
c12: defb "yellow",0
c13: defb "white",0
c14: defb "pastel blue",0
c15: defb "orange",0
c16: defb "pink",0
c17: defb "pastel magenta",0
c18: defb "bright green",0
c19: defb "sea green",0
c20: defb "bright cyan",0
c21: defb "lime",0
c22: defb "pastel green",0
c23: defb "pastel cyan",0
c24: defb "bright yellow",0
c25: defb "pastel yellow",0
c26: defb "bright white",0
baud_names:                     ; 7 bytes each, index = cfg_baud
    defb "300",0,0,0,0
    defb "2400",0,0,0
    defb "9600",0,0,0
    defb "19200",0,0
    defb "38400",0,0
    defb "57600",0,0
    defb "115200",0
    defb "31250",0,0
s_ok:      defb "OK",0
s_frame:   defb "bad frame",0
s_opcode:  defb "bad opcode",0
s_length:  defb "bad length",0
s_channel: defb "bad channel",0
s_slot:    defb "no free socket",0
s_wifi:    defb "Wi-Fi is down",0
s_connect: defb "could not connect",0
s_io:      defb "I/O error",0
s_unsup:   defb "unsupported",0
s_busy:    defb "board busy",0
s_arg:     defb "bad argument",0
s_unknown: defb "unknown error",0

; ------------------------------------------------------------ protocol text
msg_naws:       defb IAC,SB,31,0,80,0,25,IAC,SE
msg_naws_len equ $-msg_naws
msg_ttype_ansi: defb IAC,SB,24,0,"ANSI",IAC,SE
msg_ttype_len equ $-msg_ttype_ansi
msg_ttype_dumb: defb IAC,SB,24,0,"DUMB",IAC,SE
msg_dsr_ok:     defb 27,"[0n",0
msg_da:         defb 27,"[?1;0c",0
msg_key_delete: defb 27,"[3~",0
msg_key_pgup:   defb 27,"[5~",0
msg_key_pgdn:   defb 27,"[6~",0
msg_key_home:   defb 27,"[H",0
msg_key_end:    defb 27,"[F",0
msg_speed_tag:  defb "SPEED:",0

; ---------------------------------------------------------------- UI text
; ui_text codes: 1 reverse, 2 normal, 3 row col move, 4 count char repeat
msg_menu_frame:
    defb 3,0,0,1,4,80,' '
    defb 3,0,1,"PICOTERM 1.0"
    defb 3,0,35,"Telnet and RS232 terminal for PICOTRON/232/W"
    defb 3,24,0,4,80,' '
    defb 3,24,1,"In a session: COPY menu bar, ESC sends Escape, SHIFT+cursor PgUp/PgDn/Home/End"
    defb 2,0
msg_menu_body:
    defb 3,7,2,"R  Rejoin Wi-Fi"
    defb 3,8,2,"S  Refresh status"
    defb 3,9,2,"O  Configuration and colours"
    defb 3,10,2,"Q  Quit to BASIC"
    defb 0
msg_menu_wifi:
    defb 3,6,2,"C  Connect to a host (Telnet or raw TCP)"
    defb 3,19,2,"Last host: ",0
msg_menu_serial:
    defb 3,6,2,"C  Open the RS232 terminal"
    defb 3,19,2,"RS232 line: ",0
msg_line_baud:  defb " baud, 8N1",0
msg_line_flow:  defb ", XON/XOFF flow control",0
msg_opt_body:
    defb 3,2,2,1," Connection ",2
    defb 3,3,2,"M  Connect via"
    defb 3,7,2,"P  Bus pacing"
    defb 3,9,2,1," Terminal ",2
    defb 3,10,2,"E  Emulation"
    defb 3,11,2,"L  Local echo"
    defb 3,12,2,"N  Return sends"
    defb 3,13,2,"K  DEL sends"
    defb 3,15,2,1," Colours ",2
    defb 3,16,2,"I  Theme"
    defb 3,17,2,"F  Text"
    defb 3,18,2,"G  Background"
    defb 3,19,2,"H  Border"
    defb 3,21,2,"W  Save settings to PICOTERM.CFG"
    defb 3,21,42,"ESC  Back to the main menu"
    defb 3,22,2,"A letter steps forward, SHIFT and the letter steps back."
    defb 0
msg_opt_wifi:
    defb 3,4,2,"X  Telnet protocol"
    defb 3,5,2,"A  Host / IP"
    defb 3,6,2,"   Board Wi-Fi",0
msg_no_host:    defb "(none: A sets the host C connects to)",0
msg_host_help:  defb "Host name or IP, optional :port (Telnet is 23). Return keeps, ESC cancels.",0
msg_opt_serial:
    defb 3,4,2,"B  Speed (baud)"
    defb 3,5,2,"Y  Flow control"
    defb 3,6,2,"   Format"
    defb 3,6,OPT_COL,"8N1, no RTS/CTS (fixed by the board)",0
msg_saving:      defb "Saving PICOTERM.CFG...",0
msg_saved:       defb "Settings saved to PICOTERM.CFG.",0
msg_save_fail:   defb "Could not save PICOTERM.CFG: check the disc.",0
msg_st_board:  defb 3,2,2,"Board    ",0
msg_st_wifi:   defb 3,3,2,"Wi-Fi    ",0
msg_st_bus:    defb 3,4,2,"Bus      ",0
msg_no_board:  defb "no reply: check the card and its firmware",0
msg_pn:        defb "PerryNet ",0
msg_sep:       defb "  ",0
msg_w_up:      defb "connected  IP ",0
msg_w_noboard: defb "unknown: the board is not answering",0
msg_w_rssi:    defb "  signal ",0
msg_dbm:       defb " dBm",0
msg_w_idle:    defb "not joined (R to join; set up the network with sysinst)",0
msg_w_nonet:   defb "network not found",0
msg_w_fail:    defb "join failed",0
msg_w_off:     defb "radio off",0
msg_w_unknown: defb "unknown state",0
msg_auto:      defb " (auto)",0
msg_fixed:     defb " (fixed)",0
msg_errors:    defb "   transport errors ",0
msg_probe:     defb "Looking for the board...",0
msg_calibrate: defb "Measuring the fastest reliable bus pace...",0
msg_host_prompt: defb "  Host or IP[:port]: ",0
msg_connecting:  defb "Connecting... ESC cancels",0
msg_no_reply:    defb "No reply from the board.",0
msg_cancelled:   defb "Cancelled.",0
msg_connect_fail: defb "Connection failed: ",0
msg_anykey:      defb "  Press a key.",0
msg_bad_port:    defb "Use host or host:port (port 1-65535).",0
msg_need_board:  defb "The board is not answering; S retries.",0
msg_no_speed:    defb "The board did not confirm the RS232 speed.",0
msg_joining:     defb "Joining Wi-Fi... ",0
msg_joining_end: defb " s (up to 35). ESC stops waiting",0
msg_join_up:     defb "Wi-Fi is already connected: no join is needed.",0
msg_join_nossid: defb "No saved network: set up Wi-Fi with sysinst first.",0
msg_join_refused: defb "Join refused: ",0
msg_join_stopped: defb "Stopped waiting: the board may still join (S refreshes).",0
msg_join_nonet:  defb "Join failed: the saved network was not found.",0
msg_join_fail:   defb "Join failed: wrong password, driver error or timeout.",0
msg_join_off:    defb "Join failed: the board switched the radio off.",0
msg_join_timeout: defb "Not connected after 35 s.",0
msg_join_silent: defb "The board did not answer for 20 s.",0
msg_s_pre:       defb 13,10,"*** ",0
msg_s_closed:    defb "Connection closed - press a key ***",0
msg_s_lost:      defb "Connection lost - press a key ***",0
msg_s_wifi:      defb "Wi-Fi went down - press a key ***",0
msg_s_reset:     defb "The board restarted - press a key ***",0
msg_s_dead:      defb "The board stopped answering - press a key ***",0
msg_bar_d:       defb " D hang up ",0
msg_bar_l:       defb " D leave ",0
msg_bar_echo:    defb " E echo:",0
msg_bar_ret:     defb "  N Return:",0
msg_bar_del:     defb "  B DEL:",0
msg_bar_mode:    defb "  M ",0
msg_bar_end:     defb "  COPY/ESC back",0
