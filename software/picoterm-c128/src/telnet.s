; telnet.s - Telnet protocol (RFC 854/855) on the receive path. Shared with
; the CPC PICOTERM (software/picoterm/src/telnet.s); keep the two in step.
;
; telnet_filter strips commands from a receive buffer in place. Data runs
; are found with CPIR and moved with LDIR, so a buffer without IAC costs a
; single CPIR. Negotiation only ever answers a change of state, never an
; acknowledgement, which keeps it loop free (RFC 1143 in spirit).
;   We will:     BINARY 0, SGA 3, TTYPE 24, NAWS 31
;   We accept:   BINARY 0, ECHO 1, SGA 3 from the server

TS_DATA   equ 0
TS_IAC    equ 1
TS_OPT    equ 2
TS_SB     equ 3
TS_SBDATA equ 4
TS_SBIAC  equ 5

IAC  equ 255
DONT equ 254
DO   equ 253
WONT equ 252
WILL equ 251
SB   equ 250
SE   equ 240

R_ECHO equ 2                    ; tn_remote bit for ECHO

telnet_reset:
    xor a
    ld (tn_state),a
    ld (tn_local),a
    ld (tn_remote),a
    ret

; telnet_filter: HL = data, BC = length. Returns BC = new length; the data
; stays at HL.
telnet_filter:
    ld (tf_base),hl
    ld d,h
    ld e,l                      ; DE = write pointer
.next:
    ld a,b
    or c
    jr z,.done
    ld a,(tn_state)
    or a
    jr nz,.state
    push hl
    push bc
    ld a,IAC
    cpir
    jr z,.found
    pop bc                      ; no IAC: keep the rest
    pop hl
    call .move
    jr .done
.found:
    ld (tf_rest),bc
    ld (tf_after),hl
    pop hl                      ; length before the search
    or a
    sbc hl,bc
    dec hl                      ; data bytes before the IAC
    ld b,h
    ld c,l
    pop hl
    call .move
    ld a,TS_IAC
    ld (tn_state),a
    ld hl,(tf_after)
    ld bc,(tf_rest)
    jr .next
.state:
    ld a,(hl)
    inc hl
    dec bc
    push bc
    push hl
    push de
    call tn_byte
    pop de
    pop hl
    pop bc
    jr nc,.next
    ld (de),a
    inc de
    jr .next
.done:
    ld hl,(tf_base)
    ex de,hl
    or a
    sbc hl,de
    ld b,h
    ld c,l
    ret
; .move: BC bytes from HL to DE; DE advances.
.move:
    ld a,b
    or c
    ret z
    push hl
    or a
    sbc hl,de
    pop hl
    jr z,.inplace
    ldir
    ret
.inplace:
    ex de,hl
    add hl,bc
    ex de,hl
    ret

; tn_byte: A = byte in a command state. Carry set when A is data to keep.
tn_byte:
    ld c,a
    ld a,(tn_state)
    cp TS_IAC
    jr z,.iac
    cp TS_OPT
    jr z,.opt
    cp TS_SB
    jr z,.sb
    cp TS_SBDATA
    jr z,.sbdata
    ld a,c                      ; TS_SBIAC
    cp SE
    jr z,.se
    cp IAC
    jr z,.sbstore
    jr .data                    ; malformed: back to data
.iac:
    ld a,c
    cp IAC
    jr z,.literal
    cp SB
    jr z,.sbstart
    cp WILL
    jr c,.data                  ; NOP, GA, AYT... dropped
    ld (tn_cmd),a
    ld a,TS_OPT
    jr .setstate
.literal:
    xor a
    ld (tn_state),a
    ld a,IAC
    scf
    ret
.sbstart:
    ld a,TS_SB
    jr .setstate
.opt:
    xor a
    ld (tn_state),a
    ld a,c
    call tn_negotiate
    and a
    ret
.sb:
    ld a,c
    ld (tn_sbopt),a
    xor a
    ld (tn_sblen),a
    ld a,TS_SBDATA
    jr .setstate
.sbdata:
    ld a,c
    cp IAC
    jr nz,.sbstore
    ld a,TS_SBIAC
    jr .setstate
.sbstore:
    ld a,TS_SBDATA
    ld (tn_state),a
    ld a,(tn_sblen)
    cp 4
    jr nc,.drop
    ld e,a
    ld d,0
    ld hl,tn_sbbuf
    add hl,de
    ld (hl),c
    inc a
    ld (tn_sblen),a
.drop:
    and a
    ret
.se:
    xor a
    ld (tn_state),a
    call tn_subneg
    and a
    ret
.data:
    xor a
.setstate:
    ld (tn_state),a
    and a
    ret

; local_bit / remote_bit: C = option. B = mask, Z when unsupported.
local_bit:
    ld a,c
    ld b,1
    or a
    jr z,bit_found
    ld b,2
    cp 3
    jr z,bit_found
    ld b,4
    cp 24
    jr z,bit_found
    ld b,8
    cp 31
    jr z,bit_found
    xor a
    ret
bit_found:
    inc b
    dec b                       ; B is never 0: NZ
    ret
remote_bit:
    ld a,c
    ld b,1
    or a
    jr z,bit_found
    ld b,R_ECHO
    cp 1
    jr z,bit_found
    ld b,4
    cp 3
    jr z,bit_found
    xor a
    ret

; tn_negotiate: A = option, tn_cmd = WILL/WONT/DO/DONT.
tn_negotiate:
    ld c,a
    ld a,(tn_cmd)
    cp DO
    jr z,.do
    cp DONT
    jr z,.dont
    cp WILL
    jr z,.will
    call remote_bit             ; WONT
    ret z
    ld a,(tn_remote)
    and b
    ret z
    ld a,(tn_remote)
    xor b
    ld (tn_remote),a
    ld a,DONT
    jr tn_send_opt
.will:
    call remote_bit
    ld a,DONT
    jr z,tn_send_opt            ; refuse
    ld a,(tn_remote)
    and b
    ret nz
    ld a,(tn_remote)
    or b
    ld (tn_remote),a
    ld a,DO
    jr tn_send_opt
.do:
    call local_bit
    ld a,WONT
    jr z,tn_send_opt            ; refuse
    ld a,(tn_local)
    and b
    ret nz
    ld a,(tn_local)
    or b
    ld (tn_local),a
    ld a,WILL
    call tn_send_opt
    ld a,c
    cp 31
    ret nz
    ld hl,msg_naws              ; window size right after WILL NAWS
    ld b,msg_naws_len
    jp tx_bytes
.dont:
    call local_bit
    ret z
    ld a,(tn_local)
    and b
    ret z
    ld a,(tn_local)
    xor b
    ld (tn_local),a
    ld a,WONT
; tn_send_opt: IAC, A, C.
tn_send_opt:
    ld b,a
    ld a,IAC
    call tx_put
    ld a,b
    call tx_put
    ld a,c
    jp tx_put

; tn_subneg: TTYPE SEND -> IS "ANSI" (or "DUMB" in ASCII mode).
tn_subneg:
    ld a,(tn_sbopt)
    cp 24
    ret nz
    ld a,(tn_sblen)
    or a
    ret z
    ld a,(tn_sbbuf)
    cp 1
    ret nz
    ld hl,msg_ttype_ansi
    ld a,(t_emul)
    or a
    jr z,.send
    ld hl,msg_ttype_dumb
.send:
    ld b,msg_ttype_len
    jp tx_bytes

; ---------------------------------------------------------------------------
; Transmit buffer (TXBUF, page aligned, up to 255 bytes, flushed by the
; session loop).

; tx_put: A = byte. Dropped when the buffer is full. Preserves all but F.
tx_put:
    push hl
    push af
    ld a,(tx_len)
    cp 255
    jr z,.full
    ld l,a
    ld h,hi(TXBUF)
    inc a
    ld (tx_len),a
    pop af
    ld (hl),a
    pop hl
    ret
.full:
    pop af
    pop hl
    ret

; tx_bytes: HL = data, B = count.
tx_bytes:
    ld a,(hl)
    inc hl
    call tx_put
    djnz tx_bytes
    ret

; tx_str: HL = NUL-terminated string.
tx_str:
    ld a,(hl)
    or a
    ret z
    call tx_put
    inc hl
    jr tx_str

; tx_dec: A = 0-255 as decimal digits.
tx_dec:
    ld hl,num_buf
    call fmt_dec8
    ld (hl),0
    ld hl,num_buf
    jr tx_str

; fmt_dec8: A = value; writes digits at HL, HL advances.
fmt_dec8:
    ld c,0                      ; leading digit printed yet?
    ld b,100
    call .digit
    ld b,10
    call .digit
    add a,'0'
    ld (hl),a
    inc hl
    ret
.digit:
    ld d,'0'-1
.sub:
    inc d
    sub b
    jr nc,.sub
    add a,b
    ld e,a
    ld a,d
    cp '0'
    jr nz,.put
    bit 0,c
    jr z,.skip
.put:
    ld (hl),a
    inc hl
    ld c,1
.skip:
    ld a,e
    ret
