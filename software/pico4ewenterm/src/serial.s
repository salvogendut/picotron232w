; PICOTRON/232/W DB9 terminal, byte mode, 8N1, no flow control. GPL-3.0.
; Firmware 0.4.0 already implements these controls; no SLIP/Telnet on DB9.
serial_menu
    call pn_release             ; route 32: close network sockets/clear queues
serial_options
    ld hl,msg_serial_options
    call ui_text
    call serial_show_baud
    ld hl,msg_serial_format
    call ui_text
    ld a,(serial_echo)
    ld hl,msg_echo_off
    or a
    jr z,serial_show_echo
    ld hl,msg_echo_on
serial_show_echo
    call ui_text
    ld a,(serial_crlf)
    ld hl,msg_cr
    or a
    jr z,serial_show_newline
    ld hl,msg_crlf
serial_show_newline
    call ui_text
    call show_speed
    ld hl,msg_serial_keys
    call ui_text
serial_menu_key
    call KM_WAIT_CHAR
    cp '1'
    jr c,serial_menu_command
    cp '9'
    jr nc,serial_menu_command
    sub '1'
    ld (serial_rate_index),a
    jr serial_options
serial_menu_command
    and #df
    cp 'Q'
    jp z,serial_back
    cp 'C'
    jp z,serial_connect
    cp 'E'
    jr z,serial_toggle_echo
    cp 'N'
    jr z,serial_toggle_newline
    cp 'F'
    jr z,serial_toggle_speed
    jr serial_menu_key
serial_toggle_echo
    ld a,(serial_echo)
    xor 1
    ld (serial_echo),a
    jr serial_options
serial_toggle_newline
    ld a,(serial_crlf)
    xor 1
    ld (serial_crlf),a
    jr serial_options
serial_toggle_speed
    ld a,(pn_gap_count)
    xor 64^16
    ld (pn_gap_count),a
    jr serial_options
serial_back
    call pn_select              ; re-enter PerryNet without changing radio config
    jp menu
serial_connect
    call serial_configure
    jr c,serial_setup_failed
    call serial_terminal
    ; Stay in RS232 at the setup menu: let any queued UART TX drain naturally.
    jp serial_options
serial_setup_failed
    ld a,(serial_error)
    cp 3
    ld hl,msg_serial_cancel
    jr z,serial_setup_message
    ld hl,msg_serial_failed
serial_setup_message
    call ui_text
    jp serial_options

; Current rate -> A=control command, HL=expected CRLF-framed SPEED reply.
serial_rate
    ld a,(serial_rate_index)
    ld l,a
    ld h,0
    ld e,l
    ld d,h
    add hl,hl
    add hl,de
    ld de,serial_rates
    add hl,de
    ld a,(hl)
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    ex de,hl
    ret
serial_show_baud
    call serial_rate
    ld de,8                    ; skip CR LF SPEED:
    add hl,de
serial_baud_digit
    ld a,(hl)
    cp 13
    ret z
    push hl
    call TXT_OUTPUT
    pop hl
    inc hl
    jr serial_baud_digit

; Select RS232 and require the complete acknowledgement emitted only once
; the UART has actually changed speed. A bounded two-second wait is enough
; for the firmware's longest 15-bit baud-switch guard (50 ms at 300 baud).
; Preserve the selected bus profile; setup itself always uses Safe timing.
serial_configure
    xor a
    ld (serial_error),a
    ld a,(pn_gap_count)
    ld (serial_saved_gap),a
    ld a,64
    ld (pn_gap_count),a
    call pn_release
    call serial_rate
    ld (serial_expected),hl
    ld bc,USI_CTRL
    call pn_control_gap
    out (c),a
    call KL_TIME_PLEASE
    ld (serial_started),hl
    call serial_match_reply
    push af
    ld a,(serial_saved_gap)
    ld (pn_gap_count),a
    pop af
    ret
serial_match_reply
    ld hl,(serial_expected)
    ld a,(hl)
    or a
    ret z
    push hl
    call serial_wait_byte
    pop hl
    ret c
    cp (hl)
    jr nz,serial_bad_reply
    inc hl
    ld (serial_expected),hl
    jr serial_match_reply
serial_wait_byte
    call cancelled
    jr c,serial_cancel
    call KL_TIME_PLEASE
    ld de,(serial_started)
    or a
    sbc hl,de
    ld de,600
    or a
    sbc hl,de
    jr nc,serial_timeout
    ld bc,USI_CTRL
    call pn_in
    cp 1
    jr z,serial_wait_byte
    cp #ff
    jr nz,serial_bad_reply
    dec c
    call pn_in
    or a                       ; byte returned unchanged, carry clear
    ret
serial_timeout
    ld a,1
    jr serial_setup_error
serial_bad_reply
    ld a,2
    jr serial_setup_error
serial_cancel
    ld a,3
serial_setup_error
    ld (serial_error),a
    scf
    ret

serial_terminal
    call terminal_screen
    ld hl,msg_serial_connected
    call term_text
serial_loop
    call cancelled
    jp c,terminal_exit
    call serial_receive
    call serial_render
    call KM_READ_CHAR
    jr nc,serial_loop
    cp #fc
    jp z,terminal_exit
    call serial_key
    call serial_send
    jr serial_loop

; Read at most 32 bytes before checking keyboard/cancel again. HL=data, BC=n.
; These bytes go straight to the ANSI renderer: FF/C0/DB have no wire meaning.
serial_receive
    ld hl,session_rx
    ld de,0
serial_receive_loop
    ld bc,USI_CTRL
    call pn_in
    cp #ff
    jr nz,serial_receive_done
    dec c
    call pn_in
    ld (hl),a
    inc hl
    inc e
    ld a,e
    cp 32
    jr c,serial_receive_loop
serial_receive_done
    ld b,d
    ld c,e
    ld hl,session_rx
    ret
serial_render
    ld a,b
    or c
    ret z
    ld a,(hl)
    push hl
    push bc
    call PrintChar
    pop bc
    pop hl
    inc hl
    dec bc
    jr serial_render

; No IAC doubling. CR alone by default; N chooses CR+LF for Return.
serial_key
    call make_key
    ld a,(key_buffer)
    cp 13
    ret nz
    ld a,(serial_crlf)
    or a
    ret z
    ld a,10
    ld (key_buffer+1),a
    ld bc,2
    ret
serial_send
    ld a,b
    or c
    ret z
    ld a,(hl)
    call pn_out
    push hl
    push bc
    call serial_local_echo
    pop bc
    pop hl
    inc hl
    dec bc
    jr serial_send
serial_local_echo
    push af
    ld a,(serial_echo)
    or a
    jr z,serial_no_echo
    pop af
    call PrintChar
    cp 13
    ret nz
    ld a,(serial_crlf)
    or a
    ret nz
    ld a,10                    ; CR-only wire format still gets a local new line
    jp PrintChar
serial_no_echo
    pop af
    ret

serial_rates
    db 10
    dw serial_baud_300
    db 11
    dw serial_baud_2400
    db 12
    dw serial_baud_9600
    db 13
    dw serial_baud_19200
    db 14
    dw serial_baud_38400
    db 15
    dw serial_baud_57600
    db 16
    dw serial_baud_115200
    db 20
    dw serial_baud_31250
serial_baud_300 db 13,10,'SPEED:300',13,10,0
serial_baud_2400 db 13,10,'SPEED:2400',13,10,0
serial_baud_9600 db 13,10,'SPEED:9600',13,10,0
serial_baud_19200 db 13,10,'SPEED:19200',13,10,0
serial_baud_38400 db 13,10,'SPEED:38400',13,10,0
serial_baud_57600 db 13,10,'SPEED:57600',13,10,0
serial_baud_115200 db 13,10,'SPEED:115200',13,10,0
serial_baud_31250 db 13,10,'SPEED:31250',13,10,0
msg_serial_options db 13,10,'RS232 setup - 1:300 2:2400 3:9600 4:19200',13,10,'5:38400 6:57600 7:115200 8:31250',13,10,'Baud: ',0
msg_serial_format db '  8N1, no flow control',13,10,0
msg_echo_off db 'Local echo: Off   ',0
msg_echo_on db 'Local echo: On    ',0
msg_cr db 'Return: CR',13,10,0
msg_crlf db 'Return: CR+LF',13,10,0
msg_serial_keys db '1-8 Baud   E Echo   N Return   F Bus speed   C Open   Q Back to Wi-Fi',13,10,0
msg_serial_connected db 'RS232 open. SHIFT+ESC returns to setup.',13,10,0
msg_serial_failed db 'RS232 baud acknowledgement failed. Check board; press C to retry.',13,10,0
msg_serial_cancel db 'RS232 setup cancelled.',13,10,0
serial_rate_index db 2
serial_echo db 0
serial_crlf db 0
serial_error db 0
serial_saved_gap db 64
serial_expected dw 0
serial_started dw 0
