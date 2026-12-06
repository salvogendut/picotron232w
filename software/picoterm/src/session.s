; session.s - terminal sessions over Wi-Fi (PerryNet TCP) and RS232.
;
; Wi-Fi loop, pull mode: one TCP_RECV is always outstanding. Its ACK is
; collected, pending keystrokes are sent, the next TCP_RECV is posted and
; only then is the data rendered, so the board fetches the next block while
; the CPC draws this one.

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
    ld (ev_flags),a
    ld (sess_fail),a
    ret

; ---------------------------------------------------------------------------
wifi_session:
    xor a
    ld (sess_kind),a
    call session_begin
    call recv_post
.loop:
    call use_rxa
    ld hl,300
    call set_timeout
    ld a,(recv_seq)
    call pn_wait
    jr nc,.lost
    cp PN_BAD_FRAME
    jr z,.lost
    cp PN_BAD_LENGTH
    jr z,.lost
    or a
    jp nz,.gone                 ; BAD_CHANNEL and friends: socket is gone
    xor a
    ld (sess_fail),a
    ld (rx_n),hl
    call flush_tx_wifi
    call recv_post
    ld bc,(rx_n)
    ld a,b
    or c
    jr z,.idle
    ld hl,RXA+7
    ld a,(telnet_on)
    or a
    call nz,telnet_filter
    ld hl,RXA+7
    add hl,bc
    ld (hl),0
    inc hl
    ld (t_endp1),hl
    ld de,RXA+7
    call term_write
    jr .keys
.lost:                          ; no usable ACK: ask again
    ld a,(sess_fail)
    inc a
    ld (sess_fail),a
    cp 8
    jr nc,.dead
    call recv_post
.idle:
    call cursor_on
.keys:
    call poll_keys
    cp KA_MENU
    jr nz,.events
    call session_menu
    or a
    jr nz,.hangup
.events:
    ld a,(ev_flags)
    and EV_CLOSED|EV_ERROR|EV_DOWN|EV_READY
    jr z,.loop
    ld hl,msg_s_closed
    and EV_CLOSED
    jr nz,.end
    ld hl,msg_s_lost
    ld a,(ev_flags)
    and EV_ERROR
    jr nz,.end
    ld hl,msg_s_wifi
    ld a,(ev_flags)
    and EV_DOWN
    jr nz,.end
    ld hl,msg_s_reset
    jr .end
.gone:
    ld hl,msg_s_closed
    jr .end
.dead:
    ld hl,msg_s_dead
.end:
    push hl
    ld hl,msg_s_pre
    call term_print
    pop hl
    call term_print
    call cursor_on
    call wait_key
    ret
.hangup:
    call use_rxb
    ld a,(pn_chan)
    ld (pn_ch),a
    ld a,OP_CLOSE
    ld hl,0
    ld bc,0
    ld de,150
    jp pn_request1

; recv_post: post TCP_RECV for up to 511 bytes.
recv_post:
    ld a,(pn_chan)
    ld (pn_ch),a
    ld a,OP_RECV
    ld hl,recv_max
    ld bc,2
    call pn_send
    ld (recv_seq),a
    ret

; flush_tx_wifi: TCP_SEND whatever is in TXBUF. A short write keeps the
; unsent tail for the next pass.
flush_tx_wifi:
    ld a,(tx_len)
    or a
    ret z
    call use_rxb
    ld a,(pn_chan)
    ld (pn_ch),a
    ld a,(tx_len)
    ld c,a
    ld b,0
    ld hl,TXBUF
    ld a,OP_SEND
    ld de,300
    call pn_request
    ret nc                      ; keep it and try again next pass
    or a
    jr z,.all
    cp 8                        ; IO_ERROR: partial write
    jr nz,.all                  ; anything else: socket gone, drop
    ld a,(RXB+7)
    or a
    ret z
    ld c,a
    ld a,(tx_len)
    sub c
    jr z,.all
    jr c,.all
    ld (tx_len),a
    ld b,0
    ld hl,TXBUF
    add hl,bc
    ld c,a
    ld de,TXBUF
    ldir
    ret
.all:
    xor a
    ld (tx_len),a
    ret

; ---------------------------------------------------------------------------
rs232_session:
    ld a,SK_RS232
    ld (sess_kind),a
    xor a
    ld (telnet_on),a
    ld (xoff_sent),a
    ld (tx_held),a
    call session_begin
.loop:
    call rs_drain
    ld a,(cfg_flow)
    or a
    call nz,flow_rx
    ld a,b
    or c
    jr z,.idle
    ld hl,RXA
    add hl,bc
    ld (hl),0
    inc hl
    ld (t_endp1),hl
    ld de,RXA
    call term_write
    jr .keys
.idle:
    call cursor_on
.keys:
    call poll_keys
    push af
    ld a,(tx_held)              ; the far end sent XOFF: keep typing queued
    or a
    call z,flush_tx_serial
    pop af
    cp KA_MENU
    jr nz,.loop
    call session_menu
    or a
    jr z,.loop
    ld a,(xoff_sent)            ; never leave the far end stopped
    or a
    ret z
    ld a,XON
    jp board_put

; flow_rx: XON/XOFF for the RXA block of BC bytes; keeps BC. A full block
; means the board's 4 KB queue is backing up: send XOFF, and XON once a
; drain finds it empty. XOFF/XON in the data hold and release our typing;
; the terminal ignores both codes. CPIR keeps the scan to ~5 NOPs a byte.
flow_rx:
    push bc
    ld a,c
    inc a                       ; 255 bytes (B is 0): the queue had more
    ld a,(xoff_sent)
    jr nz,.short
    or a
    jr nz,.scan
    ld a,XOFF
    call board_put
    ld a,1
    jr .note
.short:
    or a
    jr z,.scan
    ld a,XON
    call board_put
    xor a
.note:
    ld (xoff_sent),a
.scan:
    pop bc
    push bc
    ld hl,RXA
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

; rs_drain: up to 255 received bytes into RXA; BC = count. Fast and turbo
; read the data port (paced) until the queue reads empty (0); a NUL is
; lost, which the terminal would ignore anyway.
rs_drain:
    ld hl,RXA
    call board_get
    jr nc,.done
    ld (hl),a
    inc hl
    ld b,254
    ld a,(burst)
    or a
    jr nz,.burst
.lp:
    call board_get
    jr nc,.done
    ld (hl),a
    inc hl
    djnz .lp
    jr .done
.burst:
    PACE
    ld a,hi(PORT_DATA)
    in a,(lo(PORT_DATA))
    or a
    jr z,.done
    ld (hl),a
    inc hl
    djnz .burst
.done:
    ld bc,RXA
    or a
    sbc hl,bc
    ld b,h
    ld c,l
    ret

; flush_tx_serial: send TXBUF straight to the serial port.
flush_tx_serial:
    ld a,(tx_len)
    or a
    ret z
    ld b,a
    ld hl,TXBUF
.lp:
    ld a,(hl)
    inc hl
    call board_put
    djnz .lp
    xor a
    ld (tx_len),a
    ret

; rs232_setup: select RS232 and the configured speed, then wait 2 s for
; the board's "SPEED:<baud>" confirmation. Carry set when it matches.
rs232_setup:
    ld a,CTRL_RS232
    call board_ctrl
    ld a,(cfg_baud)
    cp 7
    ld a,20                     ; 31250 (MIDI)
    jr z,.code
    ld a,(cfg_baud)
    add a,10
.code:
    call board_ctrl
    ld hl,600
    call set_timeout
    xor a
    ld (pn_cancel),a
.tag:
    ld de,msg_speed_tag
.tagc:
    ld a,(de)
    or a
    jr z,.digits
    call get_wait
    ret nc
    ex de,hl
    cp (hl)
    ex de,hl
    jr nz,.tag
    inc de
    jr .tagc
.digits:
    ld hl,speed_got
    ld b,7
.dl:
    call get_wait
    ret nc
    cp 13
    jr z,.cmp
    ld (hl),a
    inc hl
    djnz .dl
    and a
    ret
.cmp:
    ld (hl),0
    call baud_name
    ld de,speed_got
.cl:
    ld a,(de)
    cp (hl)
    jr nz,.bad
    or a
    jr z,.ok
    inc hl
    inc de
    jr .cl
.ok:
    scf
    ret
.bad:
    and a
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

; ---------------------------------------------------------------------------
; Keyboard. CPC codes: cursor &F0-&F3 (shift &F4-&F7, ctrl &F8-&FB),
; COPY &E0, ESC &FC (break disarmed), CLR &E2 (remapped at start-up).

; poll_keys: map waiting keys into TXBUF (and the echo buffer).
; Returns A = KA_NONE or KA_MENU.
poll_keys:
    xor a
    ld (key_action),a
    ld (echo_len),a
    ld b,16
.lp:
    push bc
    call KM_READ_CHAR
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
.ret:
    ld a,(key_action)
    ret

map_key:
    cp #E0
    jp z,.menu
    cp #FC
    jr z,.esc
    cp #E2
    jr z,.clr
    cp #7F
    jr z,.del
    cp 13
    jr z,.ret
    cp #F0
    jr c,.plain
    cp #FC
    ret nc
    sub #F0
    cp 4
    jr c,.arrow
    and 3                       ; shift/ctrl: PgUp PgDn Home End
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
.arrow:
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
.plain:
    or a
    ret z
    cp 32
    jp c,tx_put                 ; control characters as typed
    cp 127
    ret nc
    call tx_put
    jp echo_put
.esc:
    ld a,27
    jp tx_put
.clr:
    ld hl,msg_key_delete
    jp tx_str
.del:
    ld a,(cfg_bksp)
    or a
    ld a,127
    jr z,.dsend
    ld a,8
.dsend:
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

; wait_key: block until a key is pressed; A = key.
wait_key:
    call KM_WAIT_CHAR
    ret

; ---------------------------------------------------------------------------
; session_menu: COPY bar on row 24. Returns A = 1 to leave the session.
session_menu:
    call cursor_off
    call save_row24
.draw:
    ld a,24
    ld (ui_row),a
    xor a
    ld (ui_col),a
    ld a,1
    ld (ui_mode),a
    ld hl,msg_bar_d
    ld a,(sess_kind)
    or a
    jr z,.tcp
    ld hl,msg_bar_l
.tcp:
    call ui_text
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
    call ui_eol
    xor a
    ld (ui_mode),a
.key:
    call KM_WAIT_CHAR
    call to_upper
    cp 'D'
    jr z,.leave
    cp #E0
    jr z,.resume
    cp #FC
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
    call restore_row24
    ld a,1
    ret
.resume:
    call restore_row24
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
