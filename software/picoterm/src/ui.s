; ui.s - start-up, main menu, settings and exit.

; ---------------------------------------------------------------------------
main:
    push ix
    push iy
    ld (exit_sp),sp
    call KM_DISARM_BREAK        ; ESC becomes an ordinary key (&FC)
    ld a,16                     ; CLR gives &10 (same as CTRL+P): remap
    call KM_GET_TRANSLATE
    ld (saved_clr),a
    ld a,16
    ld b,#E2
    call KM_SET_TRANSLATE
    call check_config
    call build_tables
    ld a,2
    call SCR_SET_MODE
    ld hl,0
    ld (scr_offset),hl
    call crtc_offset
    call apply_colours
    ld a,(cfg_emul)
    ld (t_emul),a
    call t_reset
    call menu_frame
    ld a,(cfg_action)
    cp 2
    jr nc,.saved
    xor a
    ld (cfg_action),a
    ld hl,msg_probe
    call ui_message
    call board_start
    jp menu
; Back from the loader's save: the board was left as it was.
.saved:
    ld hl,msg_save_fail
    jr z,.note
    ld hl,msg_saved
.note:
    ld (opt_note),hl
    xor a
    ld (cfg_action),a
    ld a,(board_ok)
    or a
    call nz,pn_status
    jp options

quit:
    ld a,CTRL_RS232             ; leave the board on its power-on stream
    call board_ctrl
leave_basic:
    ld sp,(exit_sp)
    ld a,16
    ld hl,saved_clr
    ld b,(hl)
    call KM_SET_TRANSLATE
    ld hl,0
    call SCR_SET_OFFSET
    pop iy
    pop ix
    ret

; build_tables: CRC table, row offsets, fonts.
build_tables:
    ld c,0
.crc:
    ld h,c
    ld l,0
    ld b,8
.bit:
    add hl,hl
    jr nc,.nopoly
    ld a,h
    xor #10
    ld h,a
    ld a,l
    xor #21
    ld l,a
.nopoly:
    djnz .bit
    ld e,c
    ld d,hi(CRCHI)
    ld a,h
    ld (de),a
    inc d
    ld a,l
    ld (de),a
    inc c
    jr nz,.crc
    ld ix,ROW80
    ld hl,0
    ld de,80
    ld b,26
.row:
    ld (ix+0),l
    ld (ix+1),h
    inc ix
    inc ix
    add hl,de
    djnz .row
    ld hl,FONT                  ; blank glyphs for 0-31 and 127
    ld de,FONT+1
    ld bc,#7FF
    ld (hl),0
    ldir
    ld a,32                     ; printable ASCII from the machine's font
.rom:
    push af
    call TXT_GET_MATRIX
    push hl
    call KL_L_ROM_ENABLE
    ld (rom_state),a
    pop hl
    pop af
    push af
    call store_glyph
    ld a,(rom_state)
    call KL_ROM_RESTORE
    pop af
    inc a
    cp 127
    jr nz,.rom
    ld hl,font_ext              ; CP437 128-255
    ld a,128
.ext:
    push af
    call store_glyph
    pop af
    inc a
    jr nz,.ext
    ret

; store_glyph: A = code, HL = 8 scanlines; HL advances by 8.
store_glyph:
    ld e,a
    ld ix,plane_of_scan
    ld b,8
.lp:
    ld a,(ix+0)
    inc ix
    add a,hi(FONT)
    ld d,a
    ld a,(hl)
    inc hl
    ld (de),a
    djnz .lp
    ret

; check_config: replace out-of-range settings (from PICOTERM.CFG or POKEs)
; by the defaults; a theme loads its colours; text and background differ.
check_config:
    ld hl,cfg_emul
    ld de,cfg_limits
    ld b,CFG_COUNT
.lp:
    ld a,(de)                   ; number of values
    inc de
    cp (hl)
    jr z,.bad
    jr nc,.ok
.bad:
    ld a,(de)
    ld (hl),a
.ok:
    inc de
    inc hl
    djnz .lp
    xor a
    ld (cfg_host+63),a
    ld a,(cfg_theme)
    cp 5
    jr c,set_theme
    ld a,(cfg_pen)
    ld hl,cfg_paper
    cp (hl)
    ret nz
    xor a
    ld (cfg_theme),a
; set_theme: copy the colours of preset (cfg_theme), 0-4.
set_theme:
    ld a,(cfg_theme)
    ld l,a
    add a,a
    add a,l                     ; *3: paper, pen, border
    ld l,a
    ld h,0
    ld de,colour_table
    add hl,de
    ld de,cfg_pen
    ld a,(hl)
    ld (cfg_paper),a
    inc hl
    ld a,(hl)
    ld (de),a
    inc hl
    ld a,(hl)
    ld (cfg_border),a
    ret

apply_colours:
    ld a,(cfg_paper)
    ld b,a
    ld c,a
    xor a
    call SCR_SET_INK
    ld a,(cfg_pen)
    ld b,a
    ld c,a
    ld a,1
    call SCR_SET_INK
    ld a,(cfg_border)
    ld b,a
    ld c,a
    jp SCR_SET_BORDER

; board_start: talk to the board at the safe pace, then calibrate.
board_start:
    xor a
    ld (profile),a
    call apply_profile
    call pn_select_wifi
    call pn_hello
    ld a,0
    jr nc,.noboard
    inc a
.noboard:
    ld (board_ok),a
    or a
    ret z
    ld a,(cfg_pacing)
    or a
    jr nz,.fixed
    ld hl,msg_calibrate
    call ui_message
    call calibrate
    jr .status
.fixed:
    dec a
    ld (profile),a
    call apply_profile
.status:
    jp pn_status

; ---------------------------------------------------------------------------
menu:
    ld sp,(exit_sp)             ; every return to the menu starts clean
    call menu_draw
.key:
    call KM_WAIT_CHAR
    call to_upper
    ld hl,menu_keys
    call key_lookup
    jr nc,.key
    ld de,menu                  ; actions return to a fresh menu
    push de
    jp (hl)

; key_lookup: A = key, HL = table of (key, address), 0 ends. Carry set
; and HL = address when found.
key_lookup:
    ld c,(hl)
    inc c
    dec c
    jr z,.none
    inc hl
    cp c
    jr z,.hit
    inc hl
    inc hl
    jr key_lookup
.none:
    or a
    ret
.hit:
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    scf
    ret

; ---------------------------------------------------------------------------
; Configuration page. Lower case steps a setting forward, upper case (SHIFT)
; back; ESC, COPY or Return go back to the main menu.
options:
    ld sp,(exit_sp)
    call opt_draw
.key:
    call KM_WAIT_CHAR
    cp #FC
    jp z,menu
    cp #E0
    jp z,menu
    cp 13
    jp z,menu
    ld c,1
    cp 'A'
    jr c,.dir
    cp 'Z'+1
    jr nc,.dir
    ld c,#FF
.dir:
    ld b,a
    ld a,c
    ld (opt_dir),a
    ld a,b
    call to_upper
    ld hl,opt_keys
    call key_lookup
    jr nc,.key
    ld de,options
    push de
    jp (hl)

opt_draw:
    call menu_frame
    ld hl,msg_opt_body
    call ui_text
    ld hl,opt_layout
    call draw_settings
    ld a,(cfg_link)             ; only the chosen link's settings
    or a
    ld hl,msg_opt_wifi
    ld de,opt_wifi_layout
    jr z,.link
    ld hl,msg_opt_serial
    ld de,opt_serial_layout
.link:
    push af
    push de
    call ui_text
    pop hl
    call draw_settings
    pop af
    call z,opt_wifi_status
    ld a,17
    ld hl,cfg_pen
    call show_colour
    ld a,18
    ld hl,cfg_paper
    call show_colour
    ld a,19
    ld hl,cfg_border
    call show_colour
    ld hl,(opt_note)            ; result of a save, once
    ld a,h
    or l
    ret z
    call ui_message
    ld hl,0
    ld (opt_note),hl
    ret

; opt_wifi_status: host to connect to, and the board's Wi-Fi and IP.
opt_wifi_status:
    ld a,5
    ld (ui_row),a
    ld a,OPT_COL
    ld (ui_col),a
    ld hl,host_buf
    ld a,(hl)
    or a
    jr nz,.host
    ld hl,msg_no_host
.host:
    call ui_text
    ld a,6
    ld (ui_row),a
    ld a,OPT_COL
    ld (ui_col),a
    jp wifi_text

act_host:
    ld a,(cfg_link)
    or a
    ret nz
    ld hl,msg_host_help
    call ui_message
    ld a,5
    ld (ui_row),a
    ld a,OPT_COL
    ld (ui_col),a
    jp edit_host

; show_colour: A = row, HL = colour setting: " 18 bright green".
show_colour:
    ld (ui_row),a
    ld a,OPT_COL
    ld (ui_col),a
    ld a,(hl)
    push af
    cp 10
    ld a,' '
    call c,ui_char
    pop af
    push af
    call ui_dec8
    ld a,' '
    call ui_char
    pop af
    ld hl,names_ink
    call ui_pick
    jp ui_eol

; Screen with title and footer, no content.
menu_frame:
    ld hl,0                     ; unscrolled, so BASIC's view matches
    ld (scr_offset),hl
    call crtc_offset
    xor a
    ld (t_fill),a
    call cls_all
    call cursor_off_clean
    ld hl,msg_menu_frame
    jp ui_text

menu_draw:
    ld a,(cfg_emul)
    ld (t_emul),a
    call t_reset
    call menu_frame
    ld hl,msg_menu_body
    call ui_text
    call menu_status
    ld a,(cfg_link)
    or a
    jr nz,.serial
    ld hl,msg_menu_wifi
    call ui_text
    ld hl,host_buf
    jp ui_text
.serial:
    ld hl,msg_menu_serial
    call ui_text
    call baud_name
    call ui_text
    ld hl,msg_line_baud
    call ui_text
    ld a,(cfg_flow)
    or a
    ret z
    ld hl,msg_line_flow
    jp ui_text

; menu_status: board, Wi-Fi and bus lines.
menu_status:
    ld hl,msg_st_board
    call ui_text
    ld a,(board_ok)
    or a
    jr nz,.board
    ld hl,msg_no_board
    call ui_text
    jr .wifi
.board:
    ld hl,msg_pn
    call ui_text
    ld a,(hello_info)
    call ui_dec8
    ld a,'.'
    call ui_char
    ld a,(hello_info+1)
    call ui_dec8
    ld hl,msg_sep
    call ui_text
    ld hl,hello_info+10
    call ui_text
.wifi:
    call ui_eol
    ld hl,msg_st_wifi
    call ui_text
    call wifi_text
.wdone:
    call ui_eol
    ld hl,msg_st_bus
    call ui_text
    ld a,(profile)
    ld hl,names_profile
    call ui_pick
    ld hl,msg_auto
    ld a,(cfg_pacing)
    or a
    jr z,.pacing
    ld hl,msg_fixed
.pacing:
    call ui_text
    ld hl,(err_count)
    ld a,h
    or l
    jr z,.bdone
    ld hl,msg_errors
    call ui_text
    ld hl,(err_count)
    call ui_dec16
.bdone:
    jp ui_eol

; draw_settings: HL = layout of (row, column, setting, names), 0 ends.
draw_settings:
.lp:
    ld a,(hl)
    or a
    ret z
    ld (ui_row),a
    inc hl
    ld a,(hl)
    ld (ui_col),a
    inc hl
    ld e,(hl)                   ; DE = setting byte
    inc hl
    ld d,(hl)
    inc hl
    ld c,(hl)                   ; BC = name table
    inc hl
    ld b,(hl)
    inc hl
    push hl
    ld a,(ui_col)
    add a,18
    ld (ui_end),a
    ld a,(de)
    ld h,b
    ld l,c
    call ui_pick
.pad:                           ; blank to a fixed width: the other column
    ld a,(ui_end)               ; shares the row
    ld hl,ui_col
    cp (hl)
    jr z,.padded
    jr c,.padded
    ld a,' '
    call ui_char
    jr .pad
.padded:
    pop hl
    jr .lp

; wifi_text: the board's Wi-Fi state, with IP address and signal when up.
wifi_text:
    ld a,(board_ok)
    or a
    ld hl,msg_w_noboard
    jr z,.wtext
    ld a,(wifi_info)
    cp 3
    jr z,.up
    ld hl,msg_w_idle
    or a
    jr z,.wtext
    ld hl,msg_w_nonet
    cp 1
    jr z,.wtext
    ld hl,msg_w_fail
    cp 4
    jr z,.wtext
    ld hl,msg_w_off
    cp 6
    jr z,.wtext
    ld hl,msg_w_unknown
.wtext:
    jp ui_text
.up:
    ld hl,msg_w_up
    call ui_text
    ld hl,wifi_info+6
    call ui_ip
    ld hl,msg_w_rssi
    call ui_text
    ld a,(wifi_info+2)          ; dBm, a small negative number
    or a
    jp p,.rssi
    neg
    push af
    ld a,'-'
    call ui_char
    pop af
.rssi:
    call ui_dec8
    ld hl,msg_dbm
    jp ui_text

; ---------------------------------------------------------------------------
; Menu actions. Each returns to the menu loop, which redraws.

act_options:                    ; fresh Wi-Fi status for the page
    ld a,(board_ok)
    or a
    call nz,pn_status
    jp options

; edit_host: edit host_buf at the current position; ESC puts it back.
edit_host:
    ld hl,host_buf
    ld de,open_buf
    ld bc,64
    ldir
    ld hl,host_buf
    ld b,63
    call line_edit
    ret c
    ld hl,open_buf
    ld de,host_buf
    ld bc,64
    ldir
    and a
    ret

act_connect:
    ld a,(cfg_link)
    or a
    jp nz,act_rs232
    ld a,(board_ok)
    or a
    jp z,need_board
    ld a,21
    ld (ui_row),a
    xor a
    ld (ui_col),a
    ld hl,msg_host_prompt
    call ui_text
    call edit_host
    ret nc
    call parse_host             ; builds open_buf
    jr nc,.badport
    ld hl,msg_connecting
    call ui_message
    call use_rxb
    xor a
    ld (pn_ch),a
    ld a,1
    ld (pn_cancel),a
    ld a,OP_OPEN
    ld hl,open_buf
    ld bc,(open_len)
    ld de,6000                  ; 20 s; the board gives up after 15
    call pn_request1
    push af
    xor a
    ld (pn_cancel),a
    pop af
    jr nc,.nack
    or a
    jr nz,.refused
    ld a,(RXB+7)
    ld (pn_chan),a
    ld a,(cfg_telnet)
    ld (telnet_on),a
    jp wifi_session
.nack:
    cp 1
    jr z,.cancel
    ld hl,msg_no_reply
    jr show_wait
.cancel:
    call pn_select_wifi         ; abandons the pending open
    ld hl,msg_cancelled
    jr show_wait
.refused:
    push af
    ld hl,msg_connect_fail
    call ui_msg
    pop af
    call status_name
    call ui_text
    ld hl,msg_anykey
    call ui_text
    call ui_eol
    jp wait_key
.badport:
    ld hl,msg_bad_port
show_wait:
    call ui_msg
key_wait:
    ld hl,msg_anykey
    call ui_text
    call ui_eol
    jp wait_key

need_board:
    ld hl,msg_need_board
    jr show_wait

act_rs232:
    call rs232_setup
    jr c,.ok
    ld hl,msg_no_speed
    call show_wait
    jp pn_select_wifi
.ok:
    call rs232_session
    jp pn_select_wifi

; act_rejoin: the retry NETTEST makes, at the safe pace: the board's radio
; driver is busy throughout. A working link is left alone; else the board is
; asked to join its saved network and watched until it does.
act_rejoin:
    ld a,(board_ok)
    or a
    jr z,need_board
    ld a,(profile)
    ld (join_profile),a
    xor a
    ld (profile),a
    call apply_profile
    ld a,1
    ld (pn_cancel),a            ; ESC stops waiting
    call rejoin
    push af
    push de
    push hl
    xor a
    ld (pn_cancel),a
    ld a,(join_profile)
    ld (profile),a
    call apply_profile
    pop hl
    pop de
    pop af
    ret c                       ; joined: the menu shows the address
    push de
    call ui_msg
    pop hl
    ld a,h
    or l
    call nz,ui_text
    jp key_wait

; rejoin: one WIFI_CONNECT, then WIFI_STATUS a second after each answer
; until the board is connected, reports a final state (1 no network, 4
; failed, 6 radio off) or 35 s pass. Each reply may take 20 s. The firmware
; answers the request at once and joins in the background, so its answer
; says only that the join has started. Carry set when connected; else HL =
; message and DE = more text or 0.
rejoin:
    call pn_status_slow
    jp nc,.nostatus
    ld a,(wifi_info+1)          ; connected
    or a
    ld hl,msg_join_up
    ld de,0
    ret nz                      ; carry clear
    xor a
    ld (join_secs),a
    call join_progress
    call use_rxb
    xor a
    ld (pn_ch),a
    ld a,OP_JOIN
    ld hl,0
    ld bc,0
    ld de,6000                  ; 20 s: the radio restarts first
    call pn_command             ; a repeat would restart the join
    jr c,.answered
    cp 1
    jr z,.stopped
    jr .started                 ; answer lost: the status will tell
.answered:
    or a
    jr z,.started
    ld hl,msg_join_nossid
    ld de,0
    cp PN_BAD_ARGUMENT
    ret z                       ; carry clear
    call status_name
    ex de,hl
    ld hl,msg_join_refused
    and a
    ret
.started:
    call KL_TIME_PLEASE
    ld (join_start),hl
.poll:
    call pn_status_slow
    jr nc,.stopped
    ld a,(wifi_info+1)
    or a
    scf
    ret nz
    ld a,(wifi_info)
    ld hl,msg_join_nonet
    cp 1
    jr z,.failed
    ld hl,msg_join_fail
    cp 4
    jr z,.failed
    ld hl,msg_join_off
    cp 6
    jr z,.failed
    call KL_TIME_PLEASE
    ld de,(join_start)
    or a
    sbc hl,de                   ; ticks since the join started
    ld bc,300
    ld a,#FF
.secs:
    inc a
    or a
    sbc hl,bc
    jr nc,.secs
    ld (join_secs),a
    ld hl,msg_join_timeout
    cp 35
    jr nc,.failed
    call join_progress
    ld hl,300
    call set_timeout
.wait:
    call idle_check
    jr c,.wait
    or a
    jr z,.poll
.stopped:                       ; A = 1 ESC, else no reply
    ld hl,msg_join_stopped
    cp 1
    jr z,.failed
.silent:
    ld hl,msg_join_silent
.failed:
    ld de,0
    and a
    ret
.nostatus:
    ld hl,msg_cancelled
    cp 1
    jr z,.failed
    jr .silent

; join_progress: seconds waited so far, on the message line.
join_progress:
    ld hl,msg_joining
    call ui_msg
    ld a,(join_secs)
    call ui_dec8
    ld hl,msg_joining_end
    call ui_text
    jp ui_eol

act_refresh:
    call board_start
    ret

act_quit:
    jp quit

; Configuration actions: each steps one value by opt_dir. Settings of the
; link not chosen are hidden, and their keys do nothing.
act_link:
    ld hl,cfg_link
    ld b,2
    jp step
act_flow:
    ld a,(cfg_link)
    or a
    ret z
    ld hl,cfg_flow
    ld b,2
    jp step
act_emul:
    ld hl,cfg_emul
    ld b,2
    jp step
act_baud:
    ld a,(cfg_link)
    or a
    ret z
    ld hl,cfg_baud
    ld b,8
    jp step
act_echo:
    ld hl,cfg_echo
    ld b,3
    jp step
act_return:
    ld hl,cfg_return
    ld b,3
    jp step
act_bksp:
    ld hl,cfg_bksp
    ld b,2
    jp step
act_telnet:
    ld a,(cfg_link)
    or a
    ret nz
    ld hl,cfg_telnet
    ld b,2
    jp step
act_theme:                      ; presets only; custom comes from F/G/H
    ld hl,cfg_theme
    ld b,5
    call step
    call set_theme
    jp apply_colours
act_pen:
    ld hl,cfg_pen
    ld de,cfg_paper
    jr colour_step
act_paper:
    ld hl,cfg_paper
    ld de,cfg_pen
colour_step:                    ; never the other ink's colour: text must show
    ld b,27
    call step
    ld a,(de)
    cp (hl)
    call z,step
    jr custom
act_border:
    ld hl,cfg_border
    ld b,27
    call step
custom:
    ld a,5
    ld (cfg_theme),a
    jp apply_colours
act_save:                       ; the BASIC loader writes the file
    ld hl,msg_saving
    call ui_message
    ld a,1
    ld (cfg_action),a
    jp leave_basic

; step: (HL) moves by opt_dir (+1 or -1) modulo B. Keeps BC, DE, HL.
step:
    ld a,(opt_dir)
    inc a
    ld a,(hl)
    jr z,.back
    inc a
    cp b
    jr c,.set
    xor a
    jr .set
.back:
    or a
    jr nz,.down
    ld a,b
.down:
    dec a
.set:
    ld (hl),a
    ret

act_pacing:
    ld hl,cfg_pacing
    ld b,4
    call step
    ld a,(cfg_pacing)
    or a
    jr z,.auto
    dec a
    ld (profile),a
    jp apply_profile
.auto:
    ld a,(board_ok)
    or a
    ret z
    jp calibrate

; ---------------------------------------------------------------------------
; parse_host: host_buf = "name[:port]" -> open_buf/open_len for TCP_OPEN
; (pull mode, no Nagle). Carry clear on a bad port.
parse_host:
    ld hl,host_buf
    ld de,open_buf+1
    ld b,0
.name:
    ld a,(hl)
    or a
    jr z,.default
    cp ':'
    jr z,.port
    ld (de),a
    inc hl
    inc de
    inc b
    jr .name
.default:
    ld hl,23
    jr .store
.port:
    inc hl
    push de
    ld de,0
.digit:
    ld a,(hl)
    or a
    jr z,.pend
    sub '0'
    cp 10
    jr nc,.bad
    push hl
    ld h,d
    ld l,e
    add hl,hl
    jr c,.over
    add hl,hl
    jr c,.over
    add hl,de
    jr c,.over
    add hl,hl
    jr c,.over
    ld e,a
    ld d,0
    add hl,de
    jr c,.over
    ex de,hl
    pop hl
    inc hl
    jr .digit
.over:
    pop hl
.bad:
    pop de
    and a
    ret
.pend:
    ex de,hl                    ; HL = port
    pop de
    ld a,h
    or l
    jr z,.badport
.store:
    ld a,b
    or a
    jr z,.badport
    ld (open_buf),a
    ex de,hl
    ld (hl),e
    inc hl
    ld (hl),d
    inc hl
    ld (hl),3                   ; NODELAY | pull
    ld a,b
    add a,4
    ld (open_len),a
    xor a
    ld (open_len+1),a
    scf
    ret
.badport:
    and a
    ret

; status_name: A = PerryNet status -> HL = text.
status_name:
    cp 12
    jr c,.ok
    ld a,12
.ok:
    ld hl,names_status
    jp pick_entry

; ---------------------------------------------------------------------------
; line_edit: HL = buffer (NUL-terminated, edited in place), B = maximum
; length; field starts at (ui_row, ui_col). Carry set when Return is
; pressed on a non-empty line, clear on ESC.
line_edit:
    ld (le_buf),hl
    ld a,b
    ld (le_max),a
    ld a,(ui_col)
    ld (le_col),a
    xor a
    ld b,a
.len:
    ld a,(hl)
    or a
    jr z,.gotlen
    inc hl
    inc b
    jr .len
.gotlen:
    ld a,b
    ld (le_len),a
.draw:
    ld a,(le_col)
    ld (ui_col),a
    xor a
    ld (ui_mode),a
    ld hl,(le_buf)
    call ui_text
    ld a,1
    ld (ui_mode),a
    ld a,' '
    call ui_char
    xor a
    ld (ui_mode),a
    call ui_eol
.key:
    call KM_WAIT_CHAR
    cp 13
    jr z,.enter
    cp #FC
    jr z,.esc
    cp #7F
    jr z,.del
    cp 8
    jr z,.del
    cp 32
    jr c,.key
    cp 127
    jr nc,.key
    ld c,a
    ld a,(le_max)
    ld b,a
    ld a,(le_len)
    cp b
    jr nc,.key
    call .end
    ld (hl),c
    inc hl
    ld (hl),0
    ld hl,le_len
    inc (hl)
    jr .draw
.del:
    ld a,(le_len)
    or a
    jr z,.key
    dec a
    ld (le_len),a
    call .end
    ld (hl),0
    jr .draw
.end:                           ; HL = buffer + length
    ld hl,(le_buf)
    ld a,(le_len)
    ld e,a
    ld d,0
    add hl,de
    ret
.enter:
    ld a,(le_len)
    or a
    jr z,.key
    scf
    ret
.esc:
    and a
    ret

; ---------------------------------------------------------------------------
; Direct text output for menus, independent of the terminal state.
; ui_text codes: 0 end, 1 reverse on, 2 reverse off, 3 r c move,
; 4 n ch repeat.

ui_text:
    ld a,(hl)
    inc hl
    or a
    ret z
    cp 1
    jr z,.rev
    cp 2
    jr z,.norm
    cp 3
    jr z,.move
    cp 4
    jr z,.rep
    call ui_char
    jr ui_text
.rev:
    ld a,1
    ld (ui_mode),a
    jr ui_text
.norm:
    xor a
    ld (ui_mode),a
    jr ui_text
.move:
    ld a,(hl)
    inc hl
    ld (ui_row),a
    ld a,(hl)
    inc hl
    ld (ui_col),a
    jr ui_text
.rep:
    ld b,(hl)
    inc hl
    ld a,(hl)
    inc hl
.rl:
    push bc
    push af
    call ui_char
    pop af
    pop bc
    djnz .rl
    jr ui_text

; ui_char: A = character at (ui_row, ui_col); preserves HL.
ui_char:
    push hl
    push de
    ld b,a
    ld a,(ui_col)
    cp 80
    jr nc,.off
    ld c,a
    ld a,(ui_row)
    push bc
    call cell_addr
    pop bc
    ld a,(ui_mode)
    ld e,a
    ld a,b
    call draw_glyph
    ld hl,ui_col
    inc (hl)
.off:
    pop de
    pop hl
    ret

; ui_eol: blank from ui_col to the end of the row in the current mode.
ui_eol:
    ld a,(ui_col)
    cp 80
    ret nc
    ld a,' '
    call ui_char
    jr ui_eol

; ui_message: HL = text on the message line (row 23), rest of row blank.
; ui_msg leaves the row open for more text.
ui_message:
    call ui_msg
    jp ui_eol
ui_msg:
    push hl
    ld a,23
    ld (ui_row),a
    xor a
    ld (ui_col),a
    ld (ui_mode),a
    ld a,' '
    call ui_char
    pop hl
    jp ui_text

; ui_pick: HL = table of string pointers, A = index; prints the entry.
ui_pick:
    call pick_entry
    jp ui_text

pick_entry:
    add a,a
    ld e,a
    ld d,0
    add hl,de
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    ret

ui_dec8:
    ld hl,num_buf
    push hl
    call fmt_dec8
    ld (hl),0
    pop hl
    jp ui_text

; ui_dec16: HL = 0-65535 in decimal.
ui_dec16:
    ld de,num_buf
    push de
    ld c,0
    ld ix,pow10
.place:
    ld a,(ix+0)
    ld b,(ix+1)
    or b
    jr z,.last
    push de
    ld e,(ix+0)
    ld d,(ix+1)
    ld a,'0'-1
.sub:
    inc a
    or a
    sbc hl,de
    jr nc,.sub
    add hl,de
    pop de
    inc ix
    inc ix
    cp '0'
    jr nz,.put
    bit 0,c
    jr z,.place
.put:
    ld (de),a
    inc de
    ld c,1
    jr .place
.last:
    ld a,l
    add a,'0'
    ld (de),a
    inc de
    xor a
    ld (de),a
    pop hl
    jp ui_text

; ui_ip: HL = 4 address bytes.
ui_ip:
    ld b,4
.lp:
    push bc
    ld a,(hl)
    inc hl
    push hl
    call ui_dec8
    pop hl
    pop bc
    dec b
    ret z
    ld a,'.'
    push bc
    call ui_char
    pop bc
    jr .lp

; cursor_off_clean: forget a cursor wiped by a full clear.
cursor_off_clean:
    xor a
    ld (c_drawn),a
    ret
