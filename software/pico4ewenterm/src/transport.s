; PICOTRON/232/W PerryNet v1 on FBD0/FBD1. GPL-3.0, 2026-12-04.
; One outstanding request. All frames CRC checked; bounded receive and waits.
USI_DATA equ #fbd0
USI_CTRL equ #fbd1
KL_TIME_PLEASE equ #bd0d

pn_select
    ld bc,USI_CTRL
    ld a,33
    call pn_control_gap
    out (c),a
    xor a
    ld (pn_channel),a
    ld (pn_closed),a
    ld (pn_seq),a
    ret
pn_release
    ld bc,USI_CTRL
    ld a,32
    call pn_control_gap
    out (c),a
    ret

; A=opcode, HL=payload, BC=length (0..512), pn_channel=channel.
; Returns CF clear on successful ACK, HL=data, BC=data length, A=0.
; CF set: A=status or 80 timeout/81 malformed frame/82 length/83 cancel.
; ACK error payload remains accessible (e.g. partial TCP_SEND count).
pn_request
    ld (pn_tx+1),a
    ld (pn_tx+4),bc
    xor a
    ld (pn_error),a
    ld (pn_length_stage),a
    push hl
    ld hl,0
    ld (pn_observed),hl
    ld hl,512
    or a
    sbc hl,bc
    pop hl
    jp c,pn_tx_too_long
    ld a,(pn_seq)
    inc a
    jr nz,pn_seq_ok
    inc a
pn_seq_ok
    ld (pn_seq),a
    ld (pn_tx+2),a
    ld a,1
    ld (pn_tx),a
    ld a,(pn_channel)
    ld (pn_tx+3),a
    ld de,pn_tx+6
    ld a,b
    or c
    jr z,pn_no_payload
    ldir
pn_no_payload
    ld hl,(pn_tx+4)
    ld bc,6
    add hl,bc
    ld b,h
    ld c,l
    ld hl,pn_tx
    call pn_crc
    ld (hl),e
    inc hl
    ld (hl),d
    ld hl,(pn_tx+4)
    ld bc,8
    add hl,bc
    ld b,h
    ld c,l
    ld hl,pn_tx
    ld a,#c0
    call pn_out
pn_send_loop
    ld a,(hl)
    call pn_escape_out
    inc hl
    dec bc
    ld a,b
    or c
    jr nz,pn_send_loop
    ld a,#c0
    call pn_out
    xor a
    ld (pn_escape),a
    ld (pn_discard),a
    ld (pn_poll_budget),a
    ld hl,0
    ld (pn_length),hl
    call KL_TIME_PLEASE
    ld (pn_started),hl
pn_wait
    ld a,(pn_poll_budget)
    or a
    jr nz,pn_poll
    call cancelled
    jp c,pn_cancel
    call KL_TIME_PLEASE
    ld de,(pn_started)
    or a
    sbc hl,de
    ld de,6000                 ; 20 seconds; firmware DNS/TCP deadline is 15 s
    or a
    sbc hl,de
    jp nc,pn_timeout
    ld a,16                    ; check keyboard/time every 16 busy polls
pn_poll
    dec a
    ld (pn_poll_budget),a
    ld bc,USI_CTRL
    call pn_in
    cp #ff
    jr z,pn_read_byte
    xor a                      ; idle: check deadline/cancel on the next poll
    ld (pn_poll_budget),a
    jr pn_wait
pn_read_byte
    dec c
    call pn_in
    cp #c0
    jr z,pn_delimiter
    ld d,a
    ld a,(pn_discard)
    or a
    jr nz,pn_wait
    ld a,(pn_escape)
    or a
    ld a,d
    jr z,pn_unescaped
    cp #dc
    jr z,pn_escaped_end
    cp #dd
    jp nz,pn_bad_frame
    ld a,#db
    jr pn_save_escaped
pn_escaped_end
    ld a,#c0
pn_save_escaped
    ld d,a
    xor a
    ld (pn_escape),a
    ld a,d
    jr pn_append
pn_unescaped
    cp #db
    jr nz,pn_append
    ld a,1
    ld (pn_escape),a
    jr pn_wait
pn_append
    ld de,(pn_length)
    ld hl,520
    or a
    sbc hl,de
    jp z,pn_rx_too_long
    ld hl,pn_rx
    add hl,de
    ld (hl),a
    inc de
    ld (pn_length),de
    ld (pn_observed),de
    jp pn_wait
pn_delimiter
    ld a,(pn_escape)
    or a
    jp nz,pn_bad_frame
    ld bc,(pn_length)
    ld a,b
    or c
    jp z,pn_wait
    ld hl,0
    ld (pn_length),hl
    ld hl,8
    or a
    sbc hl,bc
    jp nc,pn_bad_frame          ; ACK/event needs at least one payload byte
    ld hl,(pn_rx+4)
    ld de,8
    add hl,de
    or a
    sbc hl,bc
    jp nz,pn_header_length
    ld a,(pn_rx)
    cp 1
    jp nz,pn_bad_frame
    dec bc
    dec bc
    ld hl,pn_rx
    call pn_crc
    ld a,(hl)
    cp e
    jp nz,pn_bad_frame
    inc hl
    ld a,(hl)
    cp d
    jp nz,pn_bad_frame
    ld a,(pn_rx+1)
    cp #81
    jr z,pn_event
    cp #80
    jp nz,pn_wait
    ld a,(pn_seq)
    ld hl,pn_rx+2
    cp (hl)
    jp nz,pn_wait
    ld a,(pn_channel)
    inc hl
    cp (hl)
    jp nz,pn_wait
    ld bc,(pn_rx+4)
    dec bc
    ld hl,pn_rx+7
    ld a,(pn_rx+6)
    ld (pn_error),a
    or a
    ret z
    scf
    ret
pn_event
    ld a,(pn_rx+6)
    cp 3                       ; WIFI_DOWN applies to all sockets
    jr z,pn_event_closed
    cp #11
    jr z,pn_event_channel
    cp #12
    jp nz,pn_wait
pn_event_channel
    ld a,(pn_channel)
    ld hl,pn_rx+3
    cp (hl)
    jp nz,pn_wait
pn_event_closed
    ld a,1
    ld (pn_closed),a
    jp pn_wait
pn_bad_frame
    ld a,#81
    jr pn_failure
pn_bad_length
    ld a,4                     ; valid ACK but unexpected command data size
    jr pn_length_failure
pn_tx_too_long
    ld a,1
    jr pn_length_failure
pn_rx_too_long
    ld a,2
    jr pn_length_failure
pn_header_length
    ld a,3
pn_length_failure
    ld (pn_length_stage),a
    ld a,#82
    jr pn_failure
pn_timeout
    ld a,#80
    jr pn_failure
pn_cancel
    ld a,#83
pn_failure
    ld (pn_error),a
    cp #83                     ; cancellation is not a timing fault
    jr z,pn_failure_return
    push af
    ld a,(pn_gap_count)
    cp 64
    jr z,pn_failure_safe
    ld a,64                    ; never retry a consumed TCP read / partial send
    ld (pn_gap_count),a
    ld a,1
    ld (pn_slowed),a
pn_failure_safe
    pop af
pn_failure_return
    ld bc,0
    ld hl,pn_rx+7
    scf
    ret

pn_out
    push bc
    ld bc,USI_DATA
    call pn_bus_gap
    out (c),a
    pop bc
    ret
pn_in
    call pn_bus_gap
    in a,(c)
    ret

; Startup uses the proven 64-iteration delay; optional Fast uses 16 iterations.
; These are >220 / >65 us at 4 MHz, excluding CPC waits. Route controls always
; use Safe. Real hardware must establish whether Fast has sufficient margin.
; Preserve all registers/flags: A may contain a SLIP byte, BC a loop or port.
pn_bus_gap
    push af
    push bc
    ld a,(pn_gap_count)
    ld b,a
    jr pn_bus_gap_loop
pn_control_gap
    push af
    push bc
    ld b,64
pn_bus_gap_loop
    djnz pn_bus_gap_loop
    pop bc
    pop af
    ret
pn_escape_out
    cp #c0
    jr z,pn_escape_end
    cp #db
    jp nz,pn_out
    ld a,#db
    call pn_out
    ld a,#dd
    jp pn_out
pn_escape_end
    ld a,#db
    call pn_out
    ld a,#dc
    jp pn_out

; CRC16 CCITT-FALSE: HL bytes, BC length -> DE crc, HL after bytes.
pn_crc
    ld de,#ffff
pn_crc_byte
    ld a,b
    or c
    ret z
    ld a,(hl)
    xor d
    inc hl
    push hl
    ld l,a
    ld h,pn_crc_hi/#100
    ld a,(hl)
    xor e
    ld d,a
    ld h,pn_crc_lo/#100
    ld e,(hl)
    pop hl
    dec bc
    jr pn_crc_byte

; SHIFT+ESC may cancel without consuming pending terminal keystrokes.
cancelled
    ld a,21
    call KM_TEST_KEY
    jr z,not_cancelled
    ld a,66
    call KM_TEST_KEY
    jr z,not_cancelled
    scf
    ret
not_cancelled
    or a
    ret

pn_channel db 0
pn_seq db 0
pn_closed db 0
pn_error db 0
pn_gap_count db 64
pn_slowed db 0
pn_poll_budget db 0
pn_escape db 0
pn_discard db 0
pn_length dw 0
pn_observed dw 0               ; retained last/partial frame size for HELLO dump
pn_length_stage db 0           ; 1 TX size, 2 RX overflow, 3 header, 4 ACK data
pn_started dw 0
pn_tx ds 520
pn_rx ds 520
