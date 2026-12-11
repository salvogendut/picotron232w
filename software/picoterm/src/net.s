; net.s - board port access and PerryNet v1 transport.
;
; Every port cycle is preceded by PACE: the board's bus service re-arms
; after each cycle, and cycles that come too close together are missed (a
; missed read floats to &FF, a missed write is lost). Three profiles:
;   safe   status before each byte, ~225 us between cycles (the pattern
;          proven on real boards)
;   fast   after the first byte of a frame, data reads ~70 us apart
;   turbo  the same back to back, ~28 us apart
; In both burst forms a 0 is checked against the status port, because an
; empty queue also reads 0. The frame CRC catches anything else.
; Frames: C0, SLIP-escaped (ver op seq ch len16 payload crc16), C0.

PROF_SAFE  equ 0
PROF_FAST  equ 1
PROF_TURBO equ 2

PN_OK          equ 0
PN_BAD_FRAME   equ 1
PN_BAD_LENGTH  equ 3
PN_BAD_CHANNEL equ 4
PN_BAD_ARGUMENT equ 11

OP_HELLO    equ #01
OP_JOIN     equ #12
OP_STATUS   equ #14
OP_OPEN     equ #30
OP_CLOSE    equ #31
OP_SEND     equ #32
OP_RECV     equ #35
OP_PING     equ #70

EV_READY  equ 1
EV_UP     equ 2
EV_DOWN   equ 4
EV_CLOSED equ 8
EV_ERROR  equ 16

; Wait (pace_n * 4) NOPs. Uses A.
macro PACE
    ld a,(pace_n)
@w:
    dec a
    jr nz,@w
mend

; apply_profile: load pace_n and burst for (profile). Uses A, DE, HL.
apply_profile:
    ld a,(profile)
    ld e,a
    ld d,0
    ld hl,pace_table
    add hl,de
    ld a,(hl)
    ld (pace_n),a
    ld a,(profile)
    ld (burst),a                ; 0 status per byte, 1 paced, 2 back to back
    ret

; board_ctrl: A = command for the control port. Preserves BC, DE, HL.
board_ctrl:
    push bc
    ld b,a
    PACE
    ld a,b
    ld bc,PORT_CTRL
    out (c),a
    pop bc
    ret

; board_put: A = byte for the data port. Preserves BC, DE, HL.
board_put:
    push bc
    ld b,a
    PACE
    ld a,b
    ld bc,PORT_DATA
    out (c),a
    pop bc
    ret

; board_get: carry set and A = byte if one was waiting, else carry clear.
; Preserves BC, DE, HL.
board_get:
    PACE
    ld a,hi(PORT_CTRL)
    in a,(lo(PORT_CTRL))
    inc a
    jr z,.have
    and a
    ret
.have:
    PACE
    ld a,hi(PORT_DATA)
    in a,(lo(PORT_DATA))
    scf
    ret

; get_wait: next byte with the deadline (and ESC when pn_cancel is set).
; Carry set: A = byte. Carry clear: A = 0 timeout, 1 cancelled. The
; deadline is checked on every call: with no card fitted the bus floats to
; &FF, which reads as "byte waiting" forever.
get_wait:
    call idle_check
    ret nc
    call board_get
    ret c
    jr get_wait

; idle_check: carry set to keep waiting; carry clear with A = 0 when the
; deadline has passed, A = 1 when ESC was pressed (pn_cancel only).
; Preserves BC, DE, HL.
idle_check:
    push hl
    push de
    push bc
    call KL_TIME_PLEASE
    ld de,(deadline)
    or a
    sbc hl,de
    bit 7,h
    jr z,.timeout
    ld a,(pn_cancel)
    or a
    jr z,.keep
    call KM_READ_CHAR
    jr nc,.keep
    cp #FC
    jr nz,.keep
    ld a,1
    jr .stop
.keep:
    pop bc
    pop de
    pop hl
    scf
    ret
.timeout:
    xor a
.stop:
    pop bc
    pop de
    pop hl
    and a
    ret

; set_timeout: HL = ticks (1/300 s) from now.
set_timeout:
    push hl
    call KL_TIME_PLEASE
    pop de
    add hl,de
    ld (deadline),hl
    ret

; ---------------------------------------------------------------------------
; crc_block: DE = CRC, HL = data, BC = length. HL advances.
crc_block:
    ld a,b
    or c
    ret z
.lp:
    push bc
    ld a,(hl)
    inc hl
    xor d
    ld c,a
    ld b,hi(CRCHI)
    ld a,(bc)
    xor e
    ld d,a
    inc b
    ld a,(bc)
    ld e,a
    pop bc
    dec bc
    ld a,b
    or c
    jr nz,.lp
    ret

; crc_feed: DE = CRC updated with A. Preserves BC, HL.
crc_feed:
    push hl
    xor d
    ld l,a
    ld h,hi(CRCHI)
    ld a,(hl)
    xor e
    ld d,a
    inc h
    ld e,(hl)
    pop hl
    ret

; send_esc: HL = data, BC = length, SLIP-escaped to the board.
send_esc:
    ld a,b
    or c
    ret z
.lp:
    ld a,(hl)
    inc hl
    cp #C0
    jr z,.c0
    cp #DB
    jr z,.db
    call board_put
.next:
    dec bc
    ld a,b
    or c
    jr nz,.lp
    ret
.c0:
    ld a,#DB
    call board_put
    ld a,#DC
    call board_put
    jr .next
.db:
    ld a,#DB
    call board_put
    ld a,#DD
    call board_put
    jr .next

; pn_send: A = opcode, HL = payload, BC = length, channel in pn_ch.
; Returns A = sequence number used (1-255).
pn_send:
    ld (tx_hdr+1),a
    ld a,1
    ld (tx_hdr),a
    ld a,(pn_seq)
    inc a
    jr nz,.seq
    inc a
.seq:
    ld (pn_seq),a
    ld (tx_hdr+2),a
    ld a,(pn_ch)
    ld (tx_hdr+3),a
    ld (tx_hdr+4),bc
    push hl
    push bc
    ld de,#FFFF
    ld hl,tx_hdr
    ld bc,6
    call crc_block
    pop bc
    pop hl
    push hl
    push bc
    call crc_block
    ld (tx_crc),de
    ld a,#C0
    call board_put
    ld hl,tx_hdr
    ld bc,6
    call send_esc
    pop bc
    pop hl
    call send_esc
    ld hl,tx_crc
    ld bc,2
    call send_esc
    ld a,#C0
    call board_put
    ld a,(pn_seq)
    ret

; ---------------------------------------------------------------------------
; pn_recv_frame: read the next valid frame into (rx_buf); frames longer
; than the buffer (rx_limit = first page past it) are dropped.
; Carry set: frame OK, rx_len = payload length. Carry clear: A = 0
; timeout, 1 cancelled.
;
; The CRC runs over every decoded byte, the two CRC bytes included. With
; the frame's CRC R stored low byte first, a good frame leaves
; feed(feed(R, lo), hi), which is checked at the end: feeding a byte is a
; bijection on the CRC state, so that value matches only when R is right.
pn_recv_frame:
.restart:
    ld hl,(rx_buf)
    ld de,#FFFF
    ld b,hi(CRCHI)              ; B stays on the CRC table throughout
.wait:
    call board_get
    jr c,.got
    call idle_check
    jr c,.wait
    ret
.got:
    cp #C0
    jp z,.delim
    cp #DB
    jp z,.esc
.store:
    ld (hl),a
    xor d
    ld c,a
    ld a,(bc)
    xor e
    ld d,a
    inc b
    ld a,(bc)
    ld e,a
    dec b
    inc l
    jr z,.page
.stored:
    ld a,(burst)
    or a
    jr z,.wait
    dec a
    jr z,.paced
; Turbo: data port back to back, ~28 NOPs a byte.
.burst:
    ld a,hi(PORT_DATA)
    in a,(lo(PORT_DATA))
    cp #C0
    jr nc,.high                 ; C0 and DB both live up here
    or a
    jr z,.zero
.bstore:
    ld (hl),a
    xor d
    ld c,a
    ld a,(bc)
    xor e
    ld d,a
    inc b
    ld a,(bc)
    ld e,a
    dec b
    inc l
    jr nz,.burst
    call .newpage
    jr .burst
.high:
    jp z,.delim
    cp #DB
    jr nz,.bstore
    jp .esc
.zero:
    call zero_check
    jp nc,.wait                 ; queue ran dry: wait for the rest
    xor a
    jr .bstore
; Fast: the same loop with PACE in front of every read.
.paced:
    PACE
    ld a,hi(PORT_DATA)
    in a,(lo(PORT_DATA))
    cp #C0
    jr nc,.phigh
    or a
    jr z,.pzero
.pstore:
    ld (hl),a
    xor d
    ld c,a
    ld a,(bc)
    xor e
    ld d,a
    inc b
    ld a,(bc)
    ld e,a
    dec b
    inc l
    jr nz,.paced
    call .newpage
    jr .paced
.phigh:
    jp z,.delim
    cp #DB
    jr nz,.pstore
    jp .esc
.pzero:
    call zero_check
    jp nc,.wait
    xor a
    jr .pstore
.page:
    call .newpage
    jr .stored
.newpage:                       ; H moves on; past the buffer = overlong
    inc h
    ld a,(rx_limit)
    cp h
    ret nz
    pop af                      ; drop the return address
    jp .overflow
.esc:
    call get_wait
    ret nc
    cp #DC
    jr z,.esc_c0
    cp #DD
    jr z,.esc_db
    cp #C0
    jp z,.restart
.resync:                        ; bad escape: skip to the next delimiter
    call note_error
.skip:
    call get_wait
    ret nc
    cp #C0
    jr nz,.skip
    jp .restart
.esc_c0:
    ld a,#C0
    jp .store
.esc_db:
    ld a,#DB
    jp .store
.delim:
    push hl
    ld bc,(rx_buf)
    or a
    sbc hl,bc                   ; HL = decoded length
    pop bc                      ; BC = end
    ld a,h
    or l
    jp z,.restart               ; opening delimiter
    ld a,h
    or a
    jr nz,.long
    ld a,l
    cp 8
    jr c,.bad
.long:
    ld a,l
    sub 8
    ld l,a
    ld a,h
    sbc a,0
    ld h,a
    ld (rx_len),hl
    push de
    ld h,b
    ld l,c
    dec hl
    ld b,(hl)                   ; CRC high
    dec hl
    ld c,(hl)                   ; CRC low
    ld d,b
    ld e,c
    ld a,c
    call crc_feed
    ld a,b
    call crc_feed
    pop hl
    or a
    sbc hl,de
    jr nz,.bad
    ld hl,(rx_buf)
    ld a,(hl)
    cp 1
    jr nz,.bad
    ld bc,4
    add hl,bc
    ld a,(rx_len)
    cp (hl)
    jr nz,.bad
    inc hl
    ld a,(rx_len+1)
    cp (hl)
    jr nz,.bad
    scf
    ret
.bad:
    call note_error
.overflow:                      ; garbage (or a floating bus): mind the clock
    call idle_check
    jp c,.restart
    ret

; zero_check: a burst read returned 0. Carry set if the queue still holds
; data (the 0 was a real byte), clear if it was empty.
zero_check:
    push bc
    ld b,6
.d:
    djnz .d
    pop bc
    ld a,hi(PORT_CTRL)
    in a,(lo(PORT_CTRL))
    inc a
    jr z,.data
    and a
    ret
.data:
    scf
    ret

; note_error: count a transport error. Three within 256 good frames step
; an automatic profile down. Preserves all registers.
note_error:
    push af
    push hl
    push de
    ld hl,(err_count)
    inc hl
    ld (err_count),hl
    xor a
    ld (good_run),a
    ld a,(err_run)
    inc a
    ld (err_run),a
    cp 3
    jr c,.done
    xor a
    ld (err_run),a
    ld a,(cfg_pacing)
    or a
    jr nz,.done
    ld a,(profile)
    or a
    jr z,.done
    dec a
    ld (profile),a
    call apply_profile
.done:
    pop de
    pop hl
    pop af
    ret

; ---------------------------------------------------------------------------
; pn_wait: A = sequence to match; (rx_buf), (rx_limit) and the deadline set
; by the caller. Events met on the way are recorded in ev_flags.
; Carry set: ACK, A = status, HL = data length (data at rx_buf+7).
; Carry clear: A = 0 timeout, 1 cancelled, 2 the board reported a damaged
; frame (resend).
pn_wait:
    ld (pw_seq),a
.lp:
    call pn_recv_frame
    ret nc
    ld hl,(rx_buf)
    inc hl
    ld a,(hl)
    cp #81
    jr z,.event
    cp #80
    jr nz,.lp
    inc hl
    ld b,(hl)
    ld a,(pw_seq)
    cp b
    jr z,.mine
    ld a,b
    or a
    jr nz,.lp                   ; stale ACK
    inc hl
    inc hl
    inc hl
    inc hl
    ld a,(hl)
    cp PN_BAD_FRAME
    jr z,.damaged
    cp PN_BAD_LENGTH
    jr nz,.lp
.damaged:
    ld a,2
    and a
    ret
.mine:
    ld hl,good_run
    inc (hl)
    jr nz,.counted
    xor a
    ld (err_run),a
.counted:
    ld hl,(rx_len)
    dec hl
    ld a,(rx_len)
    or a
    jr nz,.haslen
    ld a,(rx_len+1)
    or a
    jr z,.empty
.haslen:
    ld de,(rx_buf)
    ex de,hl
    ld bc,6
    add hl,bc
    ld a,(hl)                   ; status
    ex de,hl
    scf
    ret
.empty:                         ; ACK without a status byte
    ld hl,0
    ld a,PN_BAD_LENGTH
    scf
    ret
.event:
    call pn_event
    jr .lp

; pn_event: record the event frame in (rx_buf).
pn_event:
    ld hl,(rx_buf)
    ld bc,3
    add hl,bc
    ld c,(hl)                   ; channel
    inc hl
    inc hl
    inc hl
    ld a,(hl)                   ; event code
    inc hl
    cp 1
    ld b,EV_READY
    jr z,.flag
    cp 3
    ld b,EV_DOWN
    jr z,.flag
    cp 2
    jr z,.up
    cp #11
    ld b,EV_CLOSED
    jr z,.chan
    cp #12
    ld b,EV_ERROR
    ret nz
.chan:
    ld a,(pn_chan)
    cp c
    ret nz
.flag:
    ld a,(ev_flags)
    or b
    ld (ev_flags),a
    ret
.up:                            ; payload = status without 'connected'
    ld de,wifi_info
    ldi
    ld a,1
    ld (de),a
    inc de
    ld bc,26
    ldir
    ld b,EV_UP
    jr .flag

; pn_request: A = opcode, HL = payload, BC = length, DE = timeout ticks,
; channel in pn_ch, reply into (rx_buf). Retries damaged frames and
; timeouts (pn_request1: no retries; pn_command: damaged frames only, as a
; command whose reply was slow or lost may already have run). Results as
; pn_wait.
pn_command:
    push af
    ld a,1
    ld (pr_once),a
    jr pr_three
pn_request1:
    push af
    xor a
    ld (pr_once),a
    inc a
    jr pr_start
pn_request:
    push af
    xor a
    ld (pr_once),a
pr_three:
    ld a,3
pr_start:
    ld (pr_tries),a
    pop af
    ld (pr_op),a
    ld (pr_ptr),hl
    ld (pr_len),bc
    ld (pr_tmo),de
.try:
    ld hl,(pr_tmo)
    call set_timeout
    ld a,(pr_op)
    ld hl,(pr_ptr)
    ld bc,(pr_len)
    call pn_send
    call pn_wait
    jr nc,.failed
    cp PN_BAD_FRAME
    jr z,.retry
    cp PN_BAD_LENGTH
    jr z,.retry
    scf
    ret
.failed:
    cp 1
    jr z,.give_up               ; cancelled
    or a
    jr nz,.retry                ; the board reported a damaged frame
    ld a,(pr_once)
    or a
    jr z,.retry
    call note_error
    xor a                       ; timeout
    jr .give_up
.retry:
    call note_error
    ld a,(pr_tries)
    dec a
    ld (pr_tries),a
    jr nz,.try
    xor a
.give_up:
    and a
    ret

; Reply buffer selection.
use_rxa:
    ld hl,RXA
    ld a,hi(RXA)+3
    jr use_buf
use_rxb:
    ld hl,RXB
    ld a,hi(RXB)+3
use_buf:
    ld (rx_buf),hl
    ld (rx_limit),a
    ret

; ---------------------------------------------------------------------------
; pn_select_wifi: route the board to PerryNet (closing any sockets) and
; wait up to 1 s for its READY event. Carry set when READY arrived.
pn_select_wifi:
    ld a,CTRL_WIFI
    call board_ctrl
    call use_rxb
    ld hl,300
    call set_timeout
.lp:
    call pn_recv_frame
    ret nc
    ld hl,(rx_buf)
    inc hl
    ld a,(hl)
    cp #81
    jr nz,.lp
    ld bc,5
    add hl,bc
    ld a,(hl)
    cp 1
    jr nz,.lp
    scf
    ret

; pn_hello: HELLO; fills hello_info. Carry set on success.
pn_hello:
    call use_rxb
    xor a
    ld (pn_ch),a
    ld a,OP_HELLO
    ld hl,0
    ld bc,0
    ld de,150
    call pn_request
    ret nc
    or a
    ret nz                      ; carry clear: A non-zero... set NC
    ld hl,RXB+7
    ld de,hello_info
    ld bc,26
    ldir
    xor a
    ld (hello_info+25),a        ; name is NUL-terminated
    scf
    ret

; pn_status: WIFI_STATUS into wifi_info. Carry set on success.
; pn_status_slow: up to 20 s for the reply, as NETTEST allows. The board
; answers nothing while its radio driver is busy: starting the radio for a
; join, or retrying the saved network by itself every 10 s.
pn_status_slow:
    call status_setup
    ld de,6000
    call pn_command
    jr status_done
pn_status:
    call status_setup
    ld de,150
    call pn_request
status_done:
    ret nc
    or a
    jr nz,.fail
    ld hl,RXB+7
    ld de,wifi_info
    ld bc,28
    ldir
    scf
    ret
.fail:
    and a
    ret
status_setup:
    call use_rxb
    xor a
    ld (pn_ch),a
    ld a,OP_STATUS
    ld hl,0
    ld bc,0
    ret

; ping_test: one PING with a 128-byte pattern that includes 00, C0, DB and
; FF; carry set when the echo matches.
ping_test:
    ld hl,TXBUF
    xor a
.fill:
    ld (hl),a
    add a,#25
    inc l
    jp p,.fill                  ; 128 bytes: stop when L reaches &80
    ld a,#C0
    ld (TXBUF+3),a
    ld (TXBUF+90),a
    ld a,#DB
    ld (TXBUF+4),a
    ld (TXBUF+60),a
    ld a,#FF
    ld (TXBUF+5),a
    xor a
    ld (TXBUF+6),a
    ld (TXBUF+127),a
    call use_rxb
    xor a
    ld (pn_ch),a
    ld a,OP_PING
    ld hl,TXBUF
    ld bc,128
    ld de,150
    call pn_request1
    ret nc
    or a
    jr nz,.bad
    ld a,h
    or a
    jr nz,.bad
    ld a,l
    cp 128
    jr nz,.bad
    ld hl,RXB+7
    ld de,TXBUF
    ld b,128
.cmp:
    ld a,(de)
    cp (hl)
    jr nz,.bad
    inc hl
    inc de
    djnz .cmp
    scf
    ret
.bad:
    and a
    ret

; calibrate: three pings each at turbo, then fast; safe if both fail.
; Auto tops out at fast. Turbo's ~33 us read period aliases with the board
; firmware's 100 us safety sampling (1.0.0 and earlier): a run of samples
; inside healthy, short WAIT pulses latches FAULT_WAIT and the board stops
; serving the bus until USB "arm". Turbo stays available as a fixed setting.
calibrate:
    ld a,PROF_FAST
    ld (cal_try),a
.try:
    ld a,(cal_try)
    ld (profile),a
    call apply_profile
    ld b,3
.ping:
    push bc
    call ping_test
    pop bc
    jr nc,.fail
    djnz .ping
    jr .done
.fail:
    xor a                       ; resynchronise at the safe pace
    ld (profile),a
    call apply_profile
    call pn_select_wifi
    ld a,(cal_try)
    dec a
    ld (cal_try),a
    jr nz,.try
.done:
    xor a
    ld (err_run),a
    ld (good_run),a
    ret
