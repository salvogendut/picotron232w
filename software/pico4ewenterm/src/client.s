; pico4ewenterm UI and TCP session. GPL-3.0, 2026-12-04.
entry
    ld a,64
    ld (pn_gap_count),a
    xor a
    ld (pn_slowed),a
    ld (serial_echo),a
    ld (serial_crlf),a
    ld a,2
    ld (serial_rate_index),a
    ld a,2
    call SCR_SET_MODE
    ld a,66
    call KM_GET_TRANSLATE
    ld (ESC_key),a
    ld a,66
    ld b,27
    call KM_SET_TRANSLATE
    ld hl,msg_banner
    call ui_text
    call pn_select
    xor a
    ld bc,0
    ld hl,0
    ld a,1
    call pn_request
    jp c,entry_failed
    ld a,b
    or a
    jr nz,entry_hello_ok
    ld a,c
    cp 11
    jr nc,entry_hello_ok
    call pn_bad_length
    jp entry_failed
entry_hello_ok
menu
    xor a
    ld (pn_channel),a
    ld (pn_closed),a
    call wifi_status
    call c,menu_error
    call show_speed
    ld hl,msg_menu
    call ui_text
menu_key
    call KM_WAIT_CHAR
    and #df
    cp 'Q'
    jp z,quit
    cp 'R'
    jr z,menu_join
    cp 'S'
    jr z,menu
    cp 'F'
    jr z,menu_speed
    cp 'T'
    jp z,serial_menu
    cp 'C'
    jp z,connect_menu
    jr menu_key
menu_speed
    ld a,(pn_gap_count)
    xor 64^16
    ld (pn_gap_count),a
    xor a
    ld (pn_slowed),a
    jp menu
menu_error
    call show_error
    jp pn_select               ; discard any truncated/late reply before retry
menu_join
    ld a,#12
    ld bc,0
    call pn_request
    jr c,join_failed
    ld hl,msg_join
    call ui_text
    call KL_TIME_PLEASE
    ld (join_started),hl
join_wait
    call cancelled
    jp c,menu
    call wifi_status
    jr c,join_failed
    ld a,(wifi_connected)
    or a
    jp nz,menu
    ld a,(wifi_state)
    cp 1
    jp z,menu
    cp 4
    jp z,menu
    cp 6
    jp z,menu
    call KL_TIME_PLEASE
    ld de,(join_started)
    or a
    sbc hl,de
    ld de,10500
    or a
    sbc hl,de
    jp nc,menu
    call KL_TIME_PLEASE
    ld (pause_started),hl
join_pause
    call cancelled
    jp c,menu
    call KL_TIME_PLEASE
    ld de,(pause_started)
    or a
    sbc hl,de
    ld de,300
    or a
    sbc hl,de
    jr c,join_pause
    jr join_wait
join_failed
    call show_error
    jp menu
entry_failed
    ld hl,msg_no_adapter
    call ui_text
    call show_error
    call show_hello_frame
quit
    call pn_release
    ld a,(ESC_key)
    ld b,a
    ld a,66
    call KM_SET_TRANSLATE
    ld hl,msg_bye
    call ui_text
    ret

wifi_status
    ld a,#14
    ld bc,0
    call pn_request
    ret c
    ld a,b
    or a
    jp nz,pn_bad_length
    ld a,c
    cp 28
    jp nz,pn_bad_length
    ld a,(hl)
    ld (wifi_state),a
    inc hl
    ld a,(hl)
    ld (wifi_connected),a
    ld hl,msg_wifi
    call ui_text
    ld a,(wifi_state)
    call ui_decimal
    ld hl,msg_ip
    call ui_text
    ld hl,pn_rx+13
    ld b,4
wifi_ip_loop
    ld a,(hl)
    push bc
    push hl
    call ui_decimal
    pop hl
    pop bc
    inc hl
    dec b
    jr z,wifi_ip_end
    ld a,'.'
    call TXT_OUTPUT
    jr wifi_ip_loop
wifi_ip_end
    ld hl,msg_newline
    call ui_text
    or a
    ret

connect_menu
    ld a,(wifi_connected)
    or a
    jr nz,connect_prompt
    ld hl,msg_need_wifi
    call ui_text
    jp menu
connect_prompt
    ld hl,msg_host
    call ui_text
    call read_line
    jp c,menu
    call parse_host
    jr nc,connect_host_ok
    ld hl,msg_bad_host
    call ui_text
    jp menu
connect_host_ok
    ld hl,msg_connecting
    call ui_text
    xor a
    ld (pn_closed),a
    ld a,#30
    ld hl,open_payload
    ld bc,(open_length)
    call pn_request
    jr c,connect_failed
    ld a,b
    or a
    jr nz,connect_failed
    ld a,c
    cp 7
    jr nz,connect_failed
    ld a,(hl)
    or a
    jr z,connect_failed
    ld (pn_channel),a
    call terminal
    ; Cleanup is a route selection: closes all this client's sockets even if
    ; a timed-out OPEN completed late. Keep the radio/credentials intact.
    call pn_select
    jp menu
connect_failed
    call show_error
    call pn_select
    jp menu

; Firmware line editor, max 69 printable bytes. Blank/ESC returns CF.
read_line
    ld hl,host_input
    ld (input_pos),hl
    xor a
    ld (input_len),a
read_key
    call KM_WAIT_CHAR
    cp 27
    jr z,read_cancel
    cp #fc
    jr z,read_cancel
    cp 13
    jr z,read_done
    cp 127
    jr z,read_delete
    cp 8
    jr z,read_delete
    cp 33
    jr c,read_key
    cp 127
    jr nc,read_key
    ld d,a
    ld a,(input_len)
    cp 69
    jr nc,read_key
    inc a
    ld (input_len),a
    ld a,d
    ld hl,(input_pos)
    ld (hl),a
    inc hl
    ld (input_pos),hl
    call TXT_OUTPUT
    jr read_key
read_delete
    ld a,(input_len)
    or a
    jr z,read_key
    dec a
    ld (input_len),a
    ld hl,(input_pos)
    dec hl
    ld (input_pos),hl
    ld a,127
    call TXT_OUTPUT
    jr read_key
read_done
    ld hl,(input_pos)
    ld (hl),0
    ld hl,msg_newline
    call ui_text
    ld a,(input_len)
    or a
    ret nz
read_cancel
    scf
    ret

; host_input -> length-prefixed host, LE port, flags=3 (no Nagle, TCP pull).
; Reject truncation, empty/zero/overflow ports; defaults to port 23.
parse_host
    ld hl,host_input
    ld de,open_payload+1
    ld b,0
parse_name
    ld a,(hl)
    or a
    jr z,parse_default
    cp ':'
    jr z,parse_port
    cp 33
    jr c,parse_bad
    cp 127
    jr nc,parse_bad
    ld (de),a
    inc de
    inc hl
    inc b
    ld a,b
    cp 64
    jr nc,parse_bad
    jr parse_name
parse_default
    ld ix,23
    jr parse_finish
parse_port
    inc hl
    ld a,(hl)
    or a
    jr z,parse_bad
    push de
    push bc
    ld de,0
parse_digit
    ld a,(hl)
    or a
    jr z,parse_digits_done
    sub '0'
    cp 10
    jr nc,parse_digit_bad
    inc hl
    push hl
    ld h,d
    ld l,e
    add hl,hl
    jr c,parse_overflow
    push hl
    add hl,hl
    jr c,parse_overflow_pop
    add hl,hl
    jr c,parse_overflow_pop
    pop de
    add hl,de
    jr c,parse_overflow
    ld e,a
    ld d,0
    add hl,de
    jr c,parse_overflow
    ex de,hl
    pop hl
    jr parse_digit
parse_overflow_pop
    pop de
parse_overflow
    pop hl
parse_digit_bad
    pop bc
    pop de
    jr parse_bad
parse_digits_done
    ld a,d
    or e
    jr z,parse_digit_bad
    push de
    pop ix
    pop bc
    pop de
parse_finish
    ld a,b
    or a
    jr z,parse_bad
    ld (open_payload),a
    push ix
    pop hl
    ld a,l
    ld (de),a
    inc de
    ld a,h
    ld (de),a
    inc de
    ld a,3
    ld (de),a
    ld l,b
    ld h,0
    ld bc,4
    add hl,bc
    ld (open_length),hl
    or a
    ret
parse_bad
    scf
    ret

; Shared ANSI display setup; transports keep their own byte/keyboard handling.
terminal_screen
    ld a,2
    call SCR_SET_MODE
    call AllOff
    xor a
    ld (tel_state),a
    ld (tel_sb_len),a
    ld (tel_echo),a
    ld (tel_sga),a
    ld (tel_local_sga),a
    ld (tel_naws),a
    ld (tel_type),a
    ld (session_error),a
    ld (CharacterNo),a
    ld (HaveLoaded),a
    ld hl,NumberBuffer
    ld (NumberPos),hl
    ld a,#c9
    ld (JAnsi),a
    xor a
    ld (JScreenWrite),a
    ld a,12
    call ToScreen
    call SetCursorInterupt
    ret
terminal
    call terminal_screen
    ld hl,msg_connected
    call term_text
terminal_loop
    call cancelled
    jp c,terminal_exit
    ld a,(pn_closed)
    or a
    jp nz,terminal_exit
    ld a,(session_error)
    or a
    jp nz,terminal_exit
    ld hl,pull_size
    ld bc,2
    ld a,#35
    call pn_request
    jp c,terminal_fail
    push hl
    ld hl,256
    or a
    sbc hl,bc
    pop hl
    jr c,terminal_bad_size
    ld (rx_remaining),bc
    ld a,b
    or c
    ld de,session_rx
    jr z,terminal_keyboard
    ldir                          ; preserve data across negotiation ACKs
    ld hl,session_rx
    ld (rx_pointer),hl
terminal_bytes
    ld hl,(rx_pointer)
    ld a,(hl)
    inc hl
    ld (rx_pointer),hl
    call tel_byte
    ld a,(session_error)
    or a
    jr nz,terminal_fail
    ld hl,(rx_remaining)
    dec hl
    ld (rx_remaining),hl
    ld a,h
    or l
    jr z,terminal_keyboard
    ld a,l
    and 31
    jr nz,terminal_bytes
    call cancelled               ; keep SHIFT+ESC responsive during drawing
    jp c,terminal_exit
    jr terminal_bytes
terminal_bad_size
    call pn_bad_length
    jr terminal_fail
terminal_keyboard
    call KM_READ_CHAR
    jp nc,terminal_loop
    cp #fc
    jr z,terminal_exit
    call make_key
    ld a,(key_buffer)
    cp #ff
    jr z,key_iac
    cp 13
    jr z,key_enter
    jr key_send

; Common CPC key -> raw byte or ANSI arrow. No Telnet quoting or CRLF here.
make_key
    ld hl,key_buffer
    ld (hl),a
    ld bc,1
    cp #f0
    ret c
    cp #f4
    ret nc
    sub #f0
    ld e,a
    ld d,0
    ld hl,arrow_codes
    add hl,de
    ld a,(hl)
    ld (key_buffer+2),a
    ld hl,key_buffer
    ld (hl),27
    inc hl
    ld (hl),'['
    dec hl
    ld bc,3
    ret
key_iac
    ld a,#ff
    jr key_double
key_enter
    ld a,10
key_double
    ld (key_buffer+1),a
    ld bc,2
key_send
    call tcp_send
    jp nc,terminal_loop
terminal_fail
    ld a,1
    ld (session_error),a
terminal_exit
    call OffCursorInterupt
    ld a,2
    call SCR_SET_MODE
    ld a,(session_error)
    or a
    call nz,show_error
    ld hl,msg_disconnected
    jp ui_text

; Send <=64 bytes, honour count even on IO_ERROR; retry only the unsent tail.
; Fixed retry budget prevents an unresponsive peer from freezing the UI.
tcp_send
    ld (send_ptr),hl
    ld (send_left),bc
    ld a,8
    ld (send_tries),a
tcp_send_more
    ld hl,(send_ptr)
    ld bc,(send_left)
    ld a,#32
    call pn_request
    ; ACK IO_ERROR is allowed to carry a partial count. Transport errors stop.
    cp 8
    jr z,tcp_send_count
    or a
    jr nz,tcp_send_failed
tcp_send_count
    ld a,b
    or a
    jr nz,tcp_send_failed
    ld a,c
    cp 2
    jr nz,tcp_send_failed
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld hl,(send_left)
    or a
    sbc hl,de
    jr c,tcp_send_failed
    ld (send_left),hl
    ld a,h
    or l
    ret z
    ld hl,(send_ptr)
    add hl,de
    ld (send_ptr),hl
    ld a,(send_tries)
    dec a
    ld (send_tries),a
    jr nz,tcp_send_more
tcp_send_failed
    ld a,1
    ld (session_error),a
    scf
    ret

ui_text
    ld a,(hl)
    or a
    ret z
    push hl
    call TXT_OUTPUT
    pop hl
    inc hl
    jr ui_text
term_text
    ld a,(hl)
    or a
    ret z
    call PrintChar
    inc hl
    jr term_text
ui_decimal
    ld b,0
ui_hundreds
    cp 100
    jr c,ui_tens_start
    sub 100
    inc b
    jr ui_hundreds
ui_tens_start
    ld c,a
    ld a,b
    or a
    jr z,ui_tens
    add '0'
    push bc
    call TXT_OUTPUT
    pop bc
ui_tens
    ld a,c
    ld c,0
ui_tens_loop
    cp 10
    jr c,ui_units
    sub 10
    inc c
    jr ui_tens_loop
ui_units
    push af
    ld a,b
    or c
    jr z,ui_last
    ld a,c
    add '0'
    call TXT_OUTPUT
ui_last
    pop af
    add '0'
    jp TXT_OUTPUT
show_error
    ld hl,msg_error
    call ui_text
    ld a,(pn_error)
    call ui_decimal
    ld hl,msg_errors
    call ui_text
    ld a,(pn_slowed)
    or a
    ret z
    xor a
    ld (pn_slowed),a
    ld hl,msg_safe_restored
    jp ui_text
show_speed
    ld a,(pn_gap_count)
    cp 64
    ld hl,msg_speed_safe
    jp z,ui_text
    ld hl,msg_speed_fast
    jp ui_text

; Only dump startup HELLO failures, never TCP session payloads.
; All sizes/bytes are hexadecimal. pn_observed survives delimiter validation.
show_hello_frame
    ld hl,msg_frame
    call ui_text
    ld a,(pn_length_stage)
    call ui_hex8
    ld hl,msg_frame_size
    call ui_text
    ld hl,(pn_observed)
    call ui_hex16
    ld hl,msg_frame_declared
    call ui_text
    ld hl,(pn_observed)
    ld de,6
    or a
    sbc hl,de
    jr c,hello_no_header
    ld hl,(pn_rx+4)
    call ui_hex16
    jr hello_frame_bytes
hello_no_header
    ld hl,msg_unknown_length
    call ui_text
hello_frame_bytes
    ld hl,msg_frame_bytes
    call ui_text
    ld hl,(pn_observed)
    ld a,h
    or a
    ld a,16
    jr nz,hello_dump_count
    ld a,l
    cp 16
    jr c,hello_dump_count
    ld a,16
hello_dump_count
    or a
    jr z,hello_dump_end
    ld b,a
    ld hl,pn_rx
hello_dump_loop
    push bc
    push hl
    ld a,(hl)
    call ui_hex8
    ld a,' '
    call TXT_OUTPUT
    pop hl
    pop bc
    inc hl
    djnz hello_dump_loop
hello_dump_end
    ld hl,msg_newline
    jp ui_text
ui_hex16
    push hl
    ld a,h
    call ui_hex8
    pop hl
    ld a,l
ui_hex8
    push af
    rrca
    rrca
    rrca
    rrca
    and 15
    call ui_hex_digit
    pop af
    and 15
ui_hex_digit
    add '0'
    cp '9'+1
    jr c,ui_hex_print
    add 7
ui_hex_print
    jp TXT_OUTPUT

msg_banner db 'PICO4EWEN 1.0.0 - PICOTRON/232/W / Wi-Fi + RS232',13,10,'Ewenterm / M4EWENTERM: Ewen McNeill, Fergus Leen. GPLv3.',13,10,'DATA FBD0, CONTROL FBD1. Saved Wi-Fi settings.',13,10,0
msg_menu db 'C Wi-Fi connect   R Join/retry   S Status   F Speed   T RS232   Q Quit',13,10,0
msg_speed_safe db 'Bus speed: Safe',13,10,0
msg_speed_fast db 'Bus speed: Fast (experimental)',13,10,0
msg_safe_restored db 'Transport error: Safe speed restored. Reconnect to retry.',13,10,0
msg_wifi db 'Wi-Fi state ',0
msg_ip db '  IP ',0
msg_newline db 13,10,0
msg_join db 'Joining; allow 35 seconds. SHIFT+ESC cancels.',13,10,0
msg_need_wifi db 'Not connected. Use R to join with saved settings.',13,10,0
msg_no_adapter db 'PerryNet HELLO failed. See transport details below.',13,10,0
msg_frame db 'HELLO frame (hex): stage=',0
msg_frame_size db ' bytes=',0
msg_frame_declared db ' declared=',0
msg_unknown_length db '----',0
msg_frame_bytes db 13,10,'RX first 16 bytes: ',0
msg_bye db 'RS232 selected. Back to BASIC.',13,10,0
msg_host db 'Hostname or IPv4[:port] (default 23; blank cancels): ',0
msg_bad_host db 'Invalid address. Host 1-63 chars; port 1-65535.',13,10,0
msg_connecting db 'Resolving/connecting (up to 20s; SHIFT+ESC cancels)...',13,10,0
msg_connected db 'Connected. SHIFT+ESC disconnects.',13,10,0
msg_disconnected db 'Disconnected.',13,10,0
msg_error db 'PerryNet error ',0
msg_errors db ' (6 Wi-Fi down; 7 connect/DNS; 8 I/O;',13,10,'128 timeout; 129 frame/CRC; 130 length; 131 cancelled)',13,10,0
wifi_state db 0
wifi_connected db 0
join_started dw 0
pause_started dw 0
input_pos dw 0
input_len db 0
host_input ds 70
open_payload ds 68
open_length dw 0
pull_size dw 256
session_rx ds 256
rx_remaining dw 0
rx_pointer dw 0
session_error db 0
key_buffer ds 3
arrow_codes db 'A','B','D','C'
send_ptr dw 0
send_left dw 0
send_tries db 0
