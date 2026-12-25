; acia.s - the cartridge's 6551 (SwiftLink/Turbo232 compatible) at DE00h
; or DF00h (cfg_port), and the card's link register beside it.
;
; No interrupts: PICOTERM polls. The card hands over a received byte only
; once the previous one has been read, at most one per character time, and
; queues the rest, so a slow pass loses nothing. While the VDC works,
; rx_poll takes bytes into SPILL so the line keeps moving.

A_DATA  equ 0
A_STAT  equ 1
A_CMD   equ 2
A_CTRL  equ 3
A_LINK  equ 4                   ; PICOTRON link register
A_SIG   equ 5                   ; 'P' 'T'
A_ES    equ 7                   ; Turbo232 enhanced speed

ST_RDRF equ #08
ST_TDRE equ #10
ST_DCD  equ #20                 ; 1 = no carrier
CMD_RUN  equ #0B                ; DTR on, RTS on, no interrupts
CMD_DROP equ #02                ; DTR off: the modem hangs up

LK_MODEM  equ #01               ; write: 0 DB9, 1 modem
LK_CTSFLOW equ #02              ; write: the card holds its DB9 output while CTS is off
LK_WIFI   equ #04               ; read: Wi-Fi Pico fitted
LK_UP     equ #08               ; read: Wi-Fi joined
LK_ONLINE equ #10               ; read: a call is up
LK_CTS    equ #20               ; read: DB9 CTS asserted

FLOW_NONE equ 0
FLOW_XON  equ 1
FLOW_RTS  equ 2

RATE_MODEM equ 9                ; 230400: the fastest the card hands bytes over

; acia_page: B = the card's I/O page. Keeps DE, HL.
acia_page:
    ld a,(cfg_port)
    or a
    ld b,#DE
    ret z
    inc b
    ret

; card_probe: carry set (card_ok = 1) when the signature answers; the link
; register is read into card_link.
card_probe:
    xor a
    ld (card_ok),a
    call acia_page
    ld c,A_SIG
    in a,(c)
    cp 'P'
    jr nz,.no
    inc c
    in a,(c)
    cp 'T'
    jr nz,.no
    ld c,A_LINK
    in a,(c)
    ld (card_link),a
    ld a,1
    ld (card_ok),a
    scf
    ret
.no:
    and a
    ret

; card_status: card_link = the link register now. Keeps DE, HL.
card_status:
    call acia_page
    ld c,A_LINK
    in a,(c)
    ld (card_link),a
    ret

; acia_open: A = link (0 DB9, 1 modem), E = rate index (0-9): 8N1, no
; interrupts, DTR and RTS on, anything stale read away. RTS/CTS flow on
; the DB9 lets the card itself hold its output while CTS is off; the card
; also drops its RTS whenever its receive queue fills, whatever the setting.
acia_open:
    ld d,a
    or a
    jr nz,.link
    ld a,(cfg_flow)
    cp FLOW_RTS
    jr nz,.link
    set 1,d                     ; LK_CTSFLOW
.link:
    call acia_page
    ld c,A_LINK
    out (c),d
    ld c,A_STAT
    out (c),a                   ; programmed reset
    ld a,e
    ld (acia_rate),a
    ld l,a
    ld h,0
    push hl
    ld de,rate_ctrl
    add hl,de
    ld a,(hl)
    ld c,A_CTRL
    out (c),a
    pop hl
    and #0F
    jr nz,.std
    ld de,rate_es               ; enhanced speed: only while control is x0
    add hl,de
    ld a,(hl)
    ld c,A_ES
    out (c),a
.std:
    ld a,CMD_RUN
    ld c,A_CMD
    out (c),a
    ld (acia_cmd),a
    ld c,A_STAT
    in a,(c)
    ld c,A_DATA
    in a,(c)
    xor a
    ld (rx_live),a
    ld hl,0
    ld (spill_len),hl
    ld a,(acia_rate)            ; this rate's drain limits
    ld l,a
    ld h,0
    ld de,rate_quiet
    add hl,de
    ld a,(hl)
    ld (rx_quiet),a
    ld a,(acia_rate)
    add a,a
    ld l,a
    ld h,0
    ld de,rate_budget
    add hl,de
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    ld (rx_budget),hl
    ret

; rx_drain: received bytes into RXBUF, after any that rx_poll set aside,
; until the line has been quiet for about a character and a half or the
; pass budget is reached. BC = count; carry set when the budget ran out
; (so more is probably waiting).
rx_drain:
    ld de,RXBUF
    ld bc,(spill_len)
    ld a,b
    or c
    jr z,.fresh
    ld hl,SPILL
    ldir
    ld hl,0
    ld (spill_len),hl
.fresh:
    ex de,hl                    ; HL = where the next byte goes
    ld de,(rx_budget)           ; E bytes, then D runs of 256
    ld a,e
    or a
    jr z,.even
    inc d
.even:
    call acia_page              ; B = card page
    ld c,A_DATA
    ld a,(rx_quiet)
    ld ixh,a
    ld ixl,a
.lp:                            ; 71 cycles a byte, under the 87 of a
    ld a,b                      ; character at 230400 bps
    in a,(A_STAT)
    and ST_RDRF
    jr z,.empty
    ini                         ; (HL) = byte, HL + 1, B - 1
    inc b
    ld ixl,ixh                  ; quiet count afresh
    dec e
    jp nz,.lp
    dec d
    jp nz,.lp
    call .count                 ; the budget is spent
    scf
    ret
.empty:
    dec ixl
    jp nz,.lp
.count:
    ld bc,RXBUF
    or a
    sbc hl,bc
    ld b,h
    ld c,l
    ret

; rx_poll: while drawing, one received byte (if any) into SPILL. Keeps BC,
; DE, HL.
rx_poll:
    ld a,(rx_live)
    or a
    ret z
    push bc
    push hl
    ld hl,(spill_len)
    ld a,h
    cp hi(SPILL_MAX)
    jr nc,.done                 ; full: the byte waits in the card
    call acia_page
    ld c,A_STAT
    in a,(c)
    and ST_RDRF
    jr z,.done
    ld c,A_DATA
    in a,(c)
    push de
    ld de,SPILL
    add hl,de
    ld (hl),a
    pop de
    ld hl,(spill_len)
    inc hl
    ld (spill_len),hl
.done:
    pop hl
    pop bc
    ret

; acia_put: send A once the transmitter takes it (about 2 s at most).
acia_put:
    ld e,a
    call acia_page
    ld hl,0
.wait:
    ld c,A_STAT
    in a,(c)
    and ST_TDRE
    jr nz,.send
    call rx_poll
    dec hl
    ld a,h
    or l
    jr nz,.wait
    ret                         ; stuck: drop it
.send:
    ld c,A_DATA
    out (c),e
    ret

; acia_puts: HL = NUL-terminated text out.
acia_puts:
    ld a,(hl)
    or a
    ret z
    push hl
    call acia_put
    pop hl
    inc hl
    jr acia_puts

; acia_cmd_set: A = command register value, written only when it changes.
acia_cmd_set:
    ld hl,acia_cmd
    cp (hl)
    ret z
    ld (hl),a
    ld e,a
    call acia_page
    ld c,A_CMD
    out (c),e
    ret

; acia_cts: carry set when the far end lets us send (always, unless the
; flow control is RTS/CTS and CTS is off).
acia_cts:
    ld a,(cfg_flow)
    cp FLOW_RTS
    scf
    ret nz
    call card_status
    and LK_CTS
    ret z
    scf
    ret

; acia_dcd: carry set while the 6551 sees carrier.
acia_dcd:
    call acia_page
    ld c,A_STAT
    in a,(c)
    and ST_DCD
    ret nz
    scf
    ret
