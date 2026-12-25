; modem.s - Telnet and raw TCP through the card's Wi-Fi Hayes modem: the
; 6551 on the modem link at 230400 baud, AT commands, ATDT host:port, and
; CONNECT. ATNET0 makes the modem transparent, so PICOTERM does Telnet
; itself (echo, terminal type, window size), as on the CPC and the MSX.
; Hanging up drops DTR, which the modem answers by ending the call (&D2).

; modem_start: the 6551 on the modem, any old call ended, the modem set
; up. Carry set when it answered OK; otherwise HL = message.
modem_start:
    ld hl,msg_need_card
    ld a,(card_ok)
    or a
    ret z
    ld a,LK_MODEM
    ld e,RATE_MODEM
    call acia_open
    call card_status
    and LK_ONLINE
    call nz,net_hangup
    ld hl,at_setup
    call acia_puts
    ld de,30                    ; 3 s
    call modem_result
    ret c
    ld hl,msg_no_modem
    and a
    ret

; net_query: the modem's ATI1 line (Wi-Fi state, network, IP) into
; net_line for the menus.
net_query:
    xor a
    ld (net_line),a
    call card_probe
    ret nc
    ld a,(card_link)
    and LK_WIFI
    ret z
    call modem_start
    ret nc
    ld hl,at_info
    call acia_puts
.line:
    ld de,20
    call modem_line
    ret nc
    ld hl,LINEBUF               ; the WIFI line, kept
    ld a,(hl)
    cp 'W'
    jr nz,.other
    ld de,net_line
    ld bc,NET_LINE_MAX
    ldir
    xor a
    ld (de),a
    jr .line
.other:
    call result_code
    jr c,.line                  ; not a result yet
    ret

; net_open: dial HOSTZ, port net_port. Carry set on CONNECT; otherwise
; HL = message. ESC hangs up; 40 s at most.
net_open:
    call modem_start
    ret nc
    ld hl,at_dial
    call acia_puts
    ld hl,HOSTZ
    call acia_puts
    ld a,':'
    call acia_put
    ld hl,(net_port)
    ld de,num_buf
    call fmt_dec16
    xor a
    ld (de),a
    ld hl,num_buf
    call acia_puts
    ld a,13
    call acia_put
    ld de,400
    call modem_result
    jr c,.answer
    or a
    ld hl,msg_open_time
    jr z,.fail
    ld hl,msg_cancelled
.fail:
    push hl
    call net_hangup
    pop hl
    and a
    ret
.answer:                        ; A = result code
    cp RC_CONNECT
    jr z,.up
    ld hl,dial_errors
    call pick_entry
    and a
    ret
.up:                            ; the LF that ends CONNECT's line
    call tod_now
    ex de,hl
.lf:
    call acia_page
    ld c,A_STAT
    in a,(c)
    and ST_RDRF
    jr nz,.got
    push de
    call tod_since
    pop de
    ld a,l
    cp 3
    jr c,.lf
    scf
    ret
.got:
    ld c,A_DATA
    in a,(c)
    cp 10
    scf
    ret z
    ld (SPILL),a                ; host data already: the session starts with it
    ld hl,1
    ld (spill_len),hl
    scf
    ret

; net_hangup: DTR off for 0.2 s (the modem ends the call), then whatever
; the modem says about it is read away.
net_hangup:
    ld a,CMD_DROP
    call acia_cmd_set
    call tod_now
    ex de,hl
.hold:
    push de
    call tod_since
    pop de
    ld a,l
    cp 3
    jr c,.hold
    ld a,CMD_RUN
    call acia_cmd_set
; modem_quiet: read and drop input until 0.3 s pass without any.
modem_quiet:
    call tod_now
    ex de,hl
.lp:
    call acia_page
    ld c,A_STAT
    in a,(c)
    and ST_RDRF
    jr z,.idle
    ld c,A_DATA
    in a,(c)
    jr modem_quiet
.idle:
    push de
    call tod_since
    pop de
    ld a,l
    cp 3
    jr c,.lp
    ret

; modem_result: read lines for DE tenths of a second until a result code.
; Carry set and A = code; otherwise A = 0 (time out) or 1 (ESC).
modem_result:
    ld (mr_limit),de
    call tod_now
    ld (mr_t0),hl
.line:
    ld de,(mr_t0)
    call tod_since              ; HL = tenths gone
    ex de,hl
    ld hl,(mr_limit)
    or a
    sbc hl,de                   ; HL = tenths left
    jr c,.timeout
    jr z,.timeout
    ex de,hl
    call modem_line
    ret nc                      ; time out or ESC
    call result_code
    jr c,.line                  ; echo or information: the next line
    scf
    ret
.timeout:
    xor a
    ret

; result_code: LINEBUF -> carry clear and A = result code, or carry set
; when the line is not a result (echo, information).
result_code:
    ld de,result_words
    ld c,0
.try:
    ld a,(de)
    or a
    jr z,.none
    ld hl,LINEBUF
.cmp:
    ld a,(de)
    inc de
    or a
    jr z,.hit
    cp (hl)
    inc hl
    jr z,.cmp
.skip:                          ; to the next word
    ld a,(de)
    inc de
    or a
    jr nz,.skip
    inc c
    jr .try
.hit:
    ld a,c
    and a
    ret
.none:
    scf
    ret

; modem_line: one non-empty line into LINEBUF (NUL-terminated, at most 79
; characters) within DE tenths of a second. Carry set when read; otherwise
; A = 0 (time out) or 1 (ESC).
modem_line:
    ld (ml_limit),de
    call tod_now
    ld (ml_t0),hl
.restart:
    ld hl,LINEBUF
    ld (ml_ptr),hl
    xor a
    ld (hl),a
.lp:
    call acia_page
    ld c,A_STAT
    in a,(c)
    and ST_RDRF
    jr z,.idle
    ld c,A_DATA
    in a,(c)
    cp 13
    jr z,.eol
    cp 10
    jr z,.eol
    cp 32
    jr c,.lp
    ld hl,(ml_ptr)
    ld e,a
    ld a,l
    cp lo(LINEBUF+79)
    jr z,.lp
    ld (hl),e
    inc hl
    ld (hl),0
    ld (ml_ptr),hl
    jr .lp
.eol:
    ld a,(LINEBUF)
    or a
    jr z,.lp                    ; an empty line: keep reading
    scf
    ret
.idle:
    ld hl,ml_poll               ; time and keys every 256 empty polls
    inc (hl)
    jr nz,.lp
    call key_read
    jr nc,.time
    cp 27
    jr z,.esc
.time:
    ld de,(ml_t0)
    call tod_since
    ld de,(ml_limit)
    or a
    sbc hl,de
    jr c,.lp
    xor a
    ret
.esc:
    ld a,1
    and a
    ret

; fmt_dec16: HL = 0-65535 as decimal at DE; DE ends after the digits.
fmt_dec16:
    xor a
    ld (fd_lead),a
    ld bc,10000
    call .digit
    ld bc,1000
    call .digit
    ld bc,100
    call .digit
    ld bc,10
    call .digit
    ld a,l
    add a,'0'
    ld (de),a
    inc de
    ret
.digit:
    ld a,'0'-1
.sub:
    inc a
    or a
    sbc hl,bc
    jr nc,.sub
    add hl,bc
    cp '0'
    jr nz,.put
    push af
    ld a,(fd_lead)              ; no leading zeros
    or a
    jr z,.skip
    pop af
.put:
    ld (de),a
    inc de
    ld a,1
    ld (fd_lead),a
    ret
.skip:
    pop af
    ret
