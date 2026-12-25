; session.s - terminal sessions over the card's modem and its DB9.
;
; Each pass of a session loop reads what has arrived (rx_drain: until the
; line pauses or the pass budget is used), renders it into the RAM rows,
; flushes them to the VDC once, then handles the keyboard and sends what
; was typed. While the VDC copies, rx_poll keeps taking bytes in, and the
; next pass starts with them. From the MSX PICOTERM.

SK_TCP   equ 0
SK_RS232 equ 1
XON      equ 17
XOFF     equ 19

KA_NONE  equ 0
KA_MENU  equ 1

; session_begin: clean screen and terminal state for a new session.
session_begin:
    ld a,(cfg_emul)
    ld (t_emul),a
    call t_reset
    call t_clear_screen
    call telnet_reset
    xor a
    ld (tx_len),a
    ld (sess_end),a
    call status_session
    jp screen_flush

; ---------------------------------------------------------------------------
; Telnet or raw TCP through the modem (already dialled by net_open).
tcp_session:
    xor a
    ld (sess_kind),a
    call session_begin
.loop:
    call rx_drain
    ld a,b
    or c
    jr z,.idle
    ld a,(telnet_on)
    or a
    ld hl,RXBUF
    call nz,telnet_filter
    call render_rx
    jr .keys
.idle:
    call acia_dcd
    jr nc,.closed               ; carrier gone and nothing left to show
    call cursor_on
.keys:
    call poll_keys
    cp KA_MENU
    jr nz,.send
    call session_menu
    or a
    jr nz,.hangup
.send:
    call flush_tx_acia
    ld a,(sess_end)
    or a
    jr z,.loop
.closed:
    xor a
    ld (rx_live),a
    ld hl,msg_s_pre
    call term_print
    ld hl,msg_s_closed
    call term_print
    call screen_flush
    call cursor_on
    call net_hangup             ; DTR: whatever is left of the call ends
    call key_flush
    jp wait_key
.hangup:
    xor a
    ld (rx_live),a
    jp net_hangup

; render_rx: BC bytes at RXBUF through the terminal, then to the screen.
render_rx:
    ld a,b
    cp hi(1024)
    jr c,.small
    ld a,SCROLL_HW_MAX          ; a big pass: the flush redraws the screen
    ld (sc_count),a             ; anyway, so its scrolls stay in RAM
.small:
    ld hl,RXBUF
    add hl,bc
    ld (hl),0
    inc hl
    ld (t_endp1),hl
    ld a,1
    ld (rx_live),a
    ld de,RXBUF
    call term_write
    jp screen_flush

; flush_tx_acia: send TXBUF (the card queues 4 KB toward the modem).
flush_tx_acia:
    ld a,(tx_len)
    or a
    ret z
    ld hl,TXBUF
.lp:
    ld a,(hl)
    push hl
    call acia_put
    pop hl
    inc hl
    ld a,(tx_len)
    dec a
    ld (tx_len),a
    jr nz,.lp
    ret

; ---------------------------------------------------------------------------
rs232_session:
    ld a,SK_RS232
    ld (sess_kind),a
    xor a
    ld (telnet_on),a
    ld (xoff_sent),a
    ld (tx_held),a
    ld a,(cfg_baud)
    ld e,a
    xor a                       ; the DB9
    call acia_open
    call session_begin
.loop:
    call rx_drain
    push af                     ; carry: the pass budget ran out
    ld a,b
    or c
    jr z,.nodata
    ld a,(cfg_flow)
    cp FLOW_XON
    call z,xon_scan
.nodata:
    pop af
    call flow_rx
    ld a,b
    or c
    jr z,.idle
    call render_rx
    jr .keys
.idle:
    call cursor_on
.keys:
    call poll_keys
    push af
    call flush_tx_serial
    pop af
    cp KA_MENU
    jr nz,.loop
    call session_menu
    or a
    jr z,.loop
    xor a
    ld (rx_live),a
    ld a,(xoff_sent)            ; never leave the far end stopped
    or a
    ret z
    ld a,XON
    jp acia_put

; flow_rx: carry = the drain used its whole budget, so the line is busy
; and the card may be queueing. With XON/XOFF, hold the far end until a
; drain finds the line quiet again. RTS/CTS needs nothing here: the card
; drops its RTS by itself when its queue fills. Keeps BC.
flow_rx:
    push bc
    sbc a,a                     ; A = FFh when the budget ran out
    ld b,a
    ld a,(cfg_flow)
    cp FLOW_XON
    jr nz,.done
    ld a,b
    or a
    ld a,(xoff_sent)
    jr z,.short
    or a
    jr nz,.done
    ld a,XOFF
    call acia_put
    ld a,1
    ld (xoff_sent),a
    jr .done
.short:
    or a
    jr z,.done
    ld a,XON
    call acia_put
    xor a
    ld (xoff_sent),a
.done:
    pop bc
    ret

; xon_scan: XOFF/XON in the BC bytes at RXBUF hold and release our typing;
; the terminal ignores both codes. Keeps BC.
xon_scan:
    push bc
    ld hl,RXBUF
.find:
    ld a,b
    or c
    jr z,.done
    ld a,(tx_held)
    or a
    ld a,XOFF
    jr z,.cpir
    ld a,XON
.cpir:
    cpir
    jr nz,.done
    ld a,(tx_held)
    xor 1
    ld (tx_held),a
    jr .find
.done:
    pop bc
    ret

; flush_tx_serial: send TXBUF unless the far end is holding us.
flush_tx_serial:
    ld a,(tx_len)
    or a
    ret z
    ld a,(tx_held)
    or a
    ret nz
    call acia_cts
    ret nc
    jp flush_tx_acia

; ---------------------------------------------------------------------------
; Keyboard.

; poll_keys: map waiting keys into TXBUF (and the echo buffer).
; Returns A = KA_NONE or KA_MENU.
poll_keys:
    xor a
    ld (key_action),a
    ld (echo_len),a
    ld b,16
.lp:
    push bc
    call key_read
    pop bc
    jr nc,.done
    push bc
    call map_key
    pop bc
    ld a,(key_action)
    or a
    jr nz,.done
    djnz .lp
.done:
    ld a,(echo_len)
    or a
    jr z,.ret
    ld l,a
    ld h,0
    ld de,echo_buf
    add hl,de
    ld (hl),0
    inc hl
    ld (t_endp1),hl
    ld de,echo_buf
    call term_write
    call screen_flush
.ret:
    ld a,(key_action)
    ret

map_key:
    cp K_F1
    jp z,.menu
    cp K_SELECT
    jp z,.menu
    cp K_BS
    jr z,.bs
    cp K_DEL
    jr z,.del
    cp K_INS
    jr z,.ins
    cp 13
    jr z,.ret
    cp K_UP
    jr c,.plain
    cp K_PGUP
    jr nc,.nav
    sub K_UP                    ; cursor keys
    ld l,a
    ld h,0
    ld de,arrow_finals
    add hl,de
    ld c,(hl)
    ld a,27
    call tx_put
    ld a,(t_appk)
    or a
    ld a,'['
    jr z,.csi
    ld a,'O'
.csi:
    call tx_put
    ld a,c
    jp tx_put
.nav:                           ; PgUp, PgDn, Home, End
    sub K_PGUP
    cp 4
    ret nc
    add a,a
    ld l,a
    ld h,0
    ld de,nav_keys
    add hl,de
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    jp tx_str
.plain:
    or a
    ret z
    cp 32
    jp c,tx_put                 ; control characters, ESC and TAB as typed
    call tx_put
    jp echo_put
.del:
    ld hl,msg_key_delete
    jp tx_str
.ins:
    ld hl,msg_key_insert
    jp tx_str
.bs:
    ld a,(cfg_bksp)
    or a
    ld a,127
    jr z,.bsend
    ld a,8
.bsend:
    call tx_put
    ld a,8
    call echo_put
    ld a,' '
    call echo_put
    ld a,8
    jp echo_put
.ret:
    ld a,13
    call tx_put
    call return_crlf
    jr c,.lf
    ld a,(telnet_on)            ; Telnet: a bare CR goes as CR NUL
    or a
    jr z,.echo
    xor a
    call tx_put
    jr .echo
.lf:
    ld a,10
    call tx_put
.echo:
    ld a,13
    call echo_put
    ld a,10
    jp echo_put
.menu:
    ld a,KA_MENU
    ld (key_action),a
    ret

; return_crlf: carry set when Return should send CR LF.
return_crlf:
    ld a,(cfg_return)
    cp 1
    jr z,.cr
    cp 2
    jr z,.crlf
    ld a,(sess_kind)            ; auto: CR LF on TCP, CR on RS232
    cp SK_RS232
    jr z,.cr
.crlf:
    scf
    ret
.cr:
    and a
    ret

; echo_put: A = byte for local echo, when echo is in effect.
echo_put:
    ld c,a
    call echo_active
    ret nc
    ld a,(echo_len)
    cp 60
    ret nc
    ld l,a
    ld h,0
    ld de,echo_buf
    add hl,de
    ld (hl),c
    inc a
    ld (echo_len),a
    ret

; echo_active: carry set when typed characters should be shown locally.
; Auto: on for Telnet unless the server echoes, off for raw TCP and RS232.
echo_active:
    ld a,(cfg_echo)
    cp 1
    jr z,.on
    cp 2
    jr z,.off
    ld a,(sess_kind)
    cp SK_RS232
    jr z,.off
    ld a,(telnet_on)
    or a
    jr z,.off
    ld a,(tn_remote)
    and R_ECHO
    jr nz,.off
.on:
    scf
    ret
.off:
    and a
    ret

; ---------------------------------------------------------------------------
; Status bar.

; status_session: what the session is connected to, and how to get the bar.
status_session:
    ld hl,msg_st_pre
    call status_text
    ld a,(sess_kind)
    or a
    jr nz,.serial
    ld hl,msg_st_telnet
    ld a,(telnet_on)
    or a
    jr nz,.tcp
    ld hl,msg_st_raw
.tcp:
    call ui_text
    ld hl,host_buf
    call ui_text
    jr .end
.serial:
    ld hl,msg_st_rs232
    call ui_text
    call baud_name
    call ui_text
    ld hl,msg_st_8n1
    call ui_text
    ld a,(cfg_flow)
    ld hl,names_flow_short
    call ui_pick
.end:
    ld hl,msg_st_help
    jp ui_text

; session_menu: the bar on row 24. Returns A = 1 to leave the session.
session_menu:
    xor a
    ld (rx_live),a
    call cursor_off
    call screen_flush
.draw:
    ld hl,msg_bar_d
    ld a,(sess_kind)
    or a
    jr z,.tcp
    ld hl,msg_bar_l
.tcp:
    call status_text
    ld hl,msg_bar_echo
    call ui_text
    ld a,(cfg_echo)
    ld hl,names_echo
    call ui_pick
    ld hl,msg_bar_ret
    call ui_text
    ld a,(cfg_return)
    ld hl,names_return
    call ui_pick
    ld hl,msg_bar_del
    call ui_text
    ld a,(cfg_bksp)
    ld hl,names_bksp
    call ui_pick
    ld hl,msg_bar_mode
    call ui_text
    ld a,(t_emul)
    ld hl,names_emul
    call ui_pick
    ld hl,msg_bar_end
    call ui_text
    call screen_flush
.key:
    call wait_key
    call to_upper
    cp 'D'
    jr z,.leave
    cp K_F1
    jr z,.resume
    cp K_SELECT
    jr z,.resume
    cp 27
    jr z,.resume
    cp 'E'
    jr z,.echo
    cp 'N'
    jr z,.ret
    cp 'B'
    jr z,.del
    cp 'M'
    jr z,.mode
    jr .key
.echo:
    ld hl,cfg_echo
    ld b,3
    call cycle
    jp .draw
.ret:
    ld hl,cfg_return
    ld b,3
    call cycle
    jp .draw
.del:
    ld hl,cfg_bksp
    ld b,2
    call cycle
    jp .draw
.mode:
    ld a,(t_emul)
    xor 1
    ld (t_emul),a
    ld (cfg_emul),a
    call build_class
    jp .draw
.leave:
    ld a,1
    ret
.resume:
    call status_session
    call screen_flush
    xor a
    ret

; cycle: (HL) = ((HL) + 1) mod B.
cycle:
    ld a,(hl)
    inc a
    cp b
    jr c,.set
    xor a
.set:
    ld (hl),a
    ret

to_upper:
    cp 'a'
    ret c
    cp 'z'+1
    ret nc
    sub 32
    ret

; baud_name: HL = name of cfg_baud's rate.
baud_name:
    ld a,(cfg_baud)
    ld l,a
    add a,a
    add a,a
    add a,a
    sub l                       ; *7
    ld l,a
    ld h,0
    ld de,baud_names
    add hl,de
    ret
