; Streaming Telnet parser: state survives every TCP/SLIP fragment.
; Accept remote ECHO/SGA, local SGA/NAWS/TTYPE; refuse other options.
; GPL-3.0, 2026-12-04.
tel_byte
    ld d,a
    ld a,(tel_state)
    or a
    jr z,tel_data
    cp 1
    jr z,tel_command
    cp 2
    jp z,tel_option
    cp 3
    jp z,tel_sub
    ld a,d
    cp 240
    jp z,tel_sub_end
    cp 255
    jr z,tel_sub_literal
    ld a,3
    ld (tel_state),a
    ret
tel_sub_literal
    ld a,3
    ld (tel_state),a
    jp tel_sub_store
tel_data
    ld a,d
    cp 255
    jr z,tel_iac
    jp PrintChar
tel_iac
    ld a,1
    ld (tel_state),a
    ret
tel_command
    xor a
    ld (tel_state),a
    ld a,d
    cp 255
    jp z,PrintChar
    cp 250
    jr z,tel_sub_begin
    cp 251
    ret c
    cp 255
    ret nc
    ld (tel_verb),a
    ld a,2
    ld (tel_state),a
    ret
tel_sub_begin
    xor a
    ld (tel_sb_len),a
    ld a,3
    ld (tel_state),a
    ret
tel_option
    xor a
    ld (tel_state),a
    ld a,d
    ld (tel_reply+2),a
    ld a,(tel_verb)
    cp 251
    jr z,tel_will
    cp 253
    jr z,tel_do
    cp 252
    jr z,tel_wont
    ld a,d
    cp 31
    jr z,tel_stop_naws
    cp 3
    jr z,tel_stop_local_sga
    cp 24
    ret nz
    xor a
    ld (tel_type),a
    ret
tel_stop_local_sga
    xor a
    ld (tel_local_sga),a
    ret
tel_stop_naws
    xor a
    ld (tel_naws),a
    ret
tel_wont
    ld a,d
    cp 1
    jr z,tel_stop_echo
    cp 3
    ret nz
    xor a
    ld (tel_sga),a
    ret
tel_stop_echo
    xor a
    ld (tel_echo),a
    ret
tel_will
    ld a,d
    ld hl,tel_echo
    cp 1
    jr z,tel_accept_will
    ld hl,tel_sga
    cp 3
    jr z,tel_accept_will
    ld a,254
    jr tel_reply_send
tel_accept_will
    ld a,(hl)
    or a
    ret nz
    ld (hl),1
    ld a,253
    jr tel_reply_send
tel_do
    ld a,d
    cp 31
    jr z,tel_do_naws
    cp 24
    jr z,tel_do_type
    cp 3
    jr z,tel_do_sga
    ld a,252
    jr tel_reply_send
tel_do_sga
    ld a,(tel_local_sga)
    or a
    ret nz
    ld a,1
    ld (tel_local_sga),a
    ld a,251
    jr tel_reply_send
tel_do_type
    ld a,(tel_type)
    or a
    ret nz
    ld a,1
    ld (tel_type),a
    ld a,251
    jr tel_reply_send
tel_do_naws
    ld a,(tel_naws)
    or a
    ret nz
    ld a,1
    ld (tel_naws),a
    ld a,251
    call tel_reply_send
    ret c
    ld hl,tel_window
    ld bc,9
    jp tcp_send
tel_reply_send
    ld (tel_reply+1),a
    ld hl,tel_reply
    ld bc,3
    jp tcp_send
tel_sub
    ld a,d
    cp 255
    jr nz,tel_sub_store
    ld a,4
    ld (tel_state),a
    ret
tel_sub_store
    ld a,(tel_sb_len)
    cp 8
    ret nc
    ld e,a
    inc a
    ld (tel_sb_len),a
    ld hl,tel_sb
    ld a,d
    ld d,0
    add hl,de
    ld (hl),a
    ret
tel_sub_end
    xor a
    ld (tel_state),a
    ld a,(tel_type)
    or a
    ret z
    ld a,(tel_sb_len)
    cp 2
    ret nz
    ld a,(tel_sb)
    cp 24
    ret nz
    ld a,(tel_sb+1)
    cp 1
    ret nz
    ld hl,tel_identity
    ld bc,10
    jp tcp_send

tel_state db 0
tel_verb db 0
tel_echo db 0
tel_sga db 0
tel_local_sga db 0
tel_naws db 0
tel_type db 0
tel_reply db 255,0,0
tel_window db 255,250,31,0,80,0,25,255,240
tel_identity db 255,250,24,0,'ANSI',255,240
tel_sb_len db 0
tel_sb ds 8
