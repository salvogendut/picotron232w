; ui.s - start-up, main menu, settings and exit.

; ---------------------------------------------------------------------------
main:
    call sys_check
    jr c,.ok
    call print_dos
    jp quit
.ok:
    ld (exit_sp),sp
    call cfg_load
    call check_config
    call sys_take
    call unapi_init
    call uart_probe
    call net_query
    call screen_init
    jp menu

; ---------------------------------------------------------------------------
menu:
    ld sp,(exit_sp)             ; every return to the menu starts clean
    call menu_draw
    call screen_flush
.key:
    call wait_key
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
; back; ESC or Return go back to the main menu.
options:
    ld sp,(exit_sp)
    call opt_draw
    call screen_flush
.key:
    call wait_key
    cp 27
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
    ld hl,msg_opt_tcp
    ld de,opt_tcp_layout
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
    push af
    call z,opt_tcp_status
    pop af
    call nz,opt_serial_status
    ld a,17
    ld hl,cfg_pen
    call show_colour
    ld a,18
    ld hl,cfg_paper
    call show_colour
    ld hl,(opt_note)            ; result of a save, once
    ld a,h
    or l
    ret z
    call ui_message
    ld hl,0
    ld (opt_note),hl
    ret

; opt_tcp_status: host to connect to, and the network.
opt_tcp_status:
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
    jp net_text

; opt_serial_status: whether a 16550 answers at the chosen port.
opt_serial_status:
    ld a,6
    ld (ui_row),a
    ld a,OPT_COL+3
    ld (ui_col),a
    ld hl,msg_uart_ok
    ld a,(uart_ok)
    or a
    jp nz,ui_text
    ld hl,msg_uart_none
    jp ui_text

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

; show_colour: A = row, HL = colour setting: " 15 white".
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
    ld hl,names_colour
    call ui_pick
    jp ui_eol

; Screen with title and footer, no content.
menu_frame:
    xor a
    ld (t_fill),a
    call cls_all
    call cursor_off_clean
    ld hl,msg_menu_frame
    call ui_text
    ld hl,msg_footer
    jp status_text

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
    ld hl,msg_menu_tcp
    call ui_text
    ld hl,host_buf
    jp ui_text
.serial:
    ld hl,msg_menu_serial
    call ui_text
    call baud_name
    call ui_text
    ld hl,msg_line_8n1
    call ui_text
    ld a,(cfg_flow)
    ld hl,names_flow_line
    jp ui_pick

; menu_status: network and serial lines.
menu_status:
    ld hl,msg_st_net
    call ui_text
    call net_text
    call ui_eol
    ld hl,msg_st_serial
    call ui_text
    call port_name
    call ui_text
    ld hl,msg_uart_ok
    ld a,(uart_ok)
    or a
    jr nz,.uart
    ld hl,msg_uart_none
.uart:
    call ui_text
    jp ui_eol

; net_text: the TCP/IP UNAPI implementation and its network state.
net_text:
    ld a,(un_kind)
    or a
    ld hl,msg_no_unapi
    jp z,ui_text
    ld hl,un_name
    call ui_text
    ld hl,msg_sep
    call ui_text
    ld a,(net_state)
    cp 4
    jr c,.state
    ld a,4
.state:
    push af
    ld hl,names_net
    call ui_pick
    pop af
    cp 2
    ret nz
    ld a,(net_ip)
    or a
    ret z
    ld hl,msg_ip
    call ui_text
    ld hl,net_ip
    jp ui_ip

; port_name: HL = "80h" or "20h".
port_name:
    ld a,(cfg_port)
    ld hl,names_port
    jp pick_entry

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
.pad:                           ; blank to a fixed width
    ld a,(ui_end)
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

; ---------------------------------------------------------------------------
; Menu actions. Each returns to the menu loop, which redraws.

act_options:
    call net_query
    jp options

act_refresh:
    call unapi_init
    call uart_probe
    jp net_query

act_quit:
    jp quit

; edit_host: edit host_buf at the current position; ESC puts it back.
edit_host:
    ld hl,host_buf
    ld de,host_save
    ld bc,64
    ldir
    ld hl,host_buf
    ld b,63
    call line_edit
    ret c
    ld hl,host_save
    ld de,host_buf
    ld bc,64
    ldir
    and a
    ret

act_connect:
    ld a,(cfg_link)
    or a
    jr nz,act_rs232
    ld a,(un_kind)
    or a
    ld hl,msg_need_unapi
    jr z,show_wait
    ld a,21
    ld (ui_row),a
    xor a
    ld (ui_col),a
    ld (ui_mode),a
    ld hl,msg_host_prompt
    call ui_text
    call edit_host
    ret nc
    call parse_host
    ld hl,msg_bad_port
    jr nc,show_wait
    ld hl,msg_resolving
    call ui_message
    call screen_flush
    call net_resolve
    jr nc,show_wait
    ld hl,msg_connecting
    call ui_message
    call screen_flush
    call net_open
    jr nc,show_wait
    ld a,(cfg_telnet)
    ld (telnet_on),a
    jp tcp_session

act_rs232:
    call uart_probe
    ld hl,msg_need_uart
    jr nc,show_wait
    jp rs232_session

show_wait:
    call ui_msg
key_wait:
    ld hl,msg_anykey
    call ui_text
    call ui_eol
    call screen_flush
    jp wait_key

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
    ld b,3
    jp step
act_port:
    ld a,(cfg_link)
    or a
    ret z
    ld hl,cfg_port
    ld b,2
    call step
    jp uart_probe
act_emul:
    ld hl,cfg_emul
    ld b,2
    jp step
act_baud:
    ld a,(cfg_link)
    or a
    ret z
    ld hl,cfg_baud
    ld b,9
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
act_theme:                      ; presets only; custom comes from F and G
    ld hl,cfg_theme
    ld b,5
    call step
    call set_theme
    jp apply_colours
act_pen:
    ld hl,cfg_pen
    ld a,(cfg_paper)
    jr colour_step
act_paper:
    ld hl,cfg_paper
    ld a,(cfg_pen)
colour_step:                    ; 1-15, never the other colour: text must show
    ld c,a
.again:
    ld a,(opt_dir)
    add a,(hl)
    and 15
    jr nz,.set
    ld a,(opt_dir)              ; colour 0 is transparent: skip it
    add a,a
    add a,(hl)
    and 15
.set:
    ld (hl),a
    cp c
    jr z,.again
    ld a,5
    ld (cfg_theme),a
    jp apply_colours
act_save:
    call cfg_save
    ld hl,msg_saved
    jr c,.note
    ld hl,msg_save_fail
.note:
    ld (opt_note),hl
    ret

; step: (HL) moves by opt_dir (+1 or -1) modulo B. Keeps BC, DE, HL.
step:
    ld a,(opt_dir)
    add a,(hl)
    cp b
    jr c,.set
    or a
    jp m,.wrap
    xor a
    jr .set
.wrap:
    ld a,b
    dec a
.set:
    ld (hl),a
    ret

; ---------------------------------------------------------------------------
; parse_host: host_buf = "name[:port]" -> HOSTZ and net_port (23 when no
; port is given). Carry clear on a bad port or an empty name.
parse_host:
    ld hl,host_buf
    ld de,HOSTZ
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
    xor a
    ld (de),a
    ld hl,23
    jr .store
.port:
    xor a
    ld (de),a
    inc hl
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
    and a
    ret
.pend:
    ex de,hl                    ; HL = port
    ld a,h
    or l
    jr z,.bad
.store:
    ld (net_port),hl
    ld a,b
    or a
    ret z                       ; no name (carry is clear)
    scf
    ret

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
    ld a,#FF
    ld (ui_mode),a
    ld a,' '
    call ui_char                ; the cursor
    xor a
    ld (ui_mode),a
    call ui_eol
    call screen_flush
.key:
    call wait_key
    cp 13
    jr z,.enter
    cp 27
    jr z,.esc
    cp K_BS
    jr z,.del
    cp K_DEL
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
; Text output for menus, independent of the terminal state.
; ui_text codes: 0 end, 1 highlight on, 2 highlight off, 3 r c move,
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
    ld a,#FF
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

; ui_char: A = character at (ui_row, ui_col) in highlight ui_mode; keeps
; HL and DE. The status bar (row 25) keeps its own highlight.
ui_char:
    push hl
    push de
    ld b,a
    ld a,(ui_col)
    cp 80
    jr nc,.off
    ld c,a
    ld a,(ui_row)
    call mark_dirty
    push af
    call row_base
    push hl
    ld a,l
    add a,c
    ld l,a
    ld (hl),b
    pop hl
    pop af
    cp 25
    jr z,.next
    ld b,1
    ld a,(ui_mode)
    call attr_range
.next:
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
