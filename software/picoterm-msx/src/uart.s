; uart.s - the DB9 as a 16550 at port 80h or 20h (cfg_port), as on the
; PICOTRON MSX cartridge and msx-ram-serial. No interrupts: the receive FIFO
; is polled (the cartridge's holds 4 KB). Speeds are 115200 / divisor.

U_RBR equ 0                     ; receive buffer / transmit holding
U_IER equ 1                     ; interrupt enable / divisor high
U_FCR equ 2                     ; FIFO control (write)
U_LCR equ 3
U_MCR equ 4
U_LSR equ 5
U_MSR equ 6
U_SCR equ 7

LSR_DR   equ #01
LSR_THRE equ #20
MSR_CTS  equ #10
MCR_RUN  equ #0B                ; DTR, RTS, OUT2
MCR_HOLD equ #09                ; DTR, OUT2: RTS off asks the far end to wait

FLOW_NONE equ 0
FLOW_XON  equ 1
FLOW_RTS  equ 2

RS_ROUND equ 16                 ; drains of 256 bytes per pass: up to 4 KB,
                                ; all of RXBUF. With 512 bytes, a flood at
                                ; 115200 baud outran the screen flushes,
                                ; and RTS/CTS left the line idle a third
                                ; of the time.

; uart_ports: the register ports for cfg_port into ur_data, ur_lsr, ur_msr,
; ur_mcr. A = base.
uart_ports:
    ld a,(cfg_port)
    or a
    ld a,#80
    jr z,.base
    ld a,#20
.base:
    ld (ur_data),a
    add a,U_MCR
    ld (ur_mcr),a
    inc a
    ld (ur_lsr),a
    inc a
    ld (ur_msr),a
    sub U_MSR
    ret

; uart_probe: carry set (and uart_ok = 1) when the scratch register keeps
; what is written to it. An empty port reads FFh.
uart_probe:
    xor a
    ld (uart_ok),a
    call uart_ports
    add a,U_SCR
    ld c,a
    ld a,#5A
    out (c),a
    in a,(c)
    cp #5A
    jr nz,.no
    ld a,#A5
    out (c),a
    in a,(c)
    cp #A5
    jr nz,.no
    ld a,1
    ld (uart_ok),a
    scf
    ret
.no:
    and a
    ret

; uart_open: cfg_baud, 8N1, FIFOs on and cleared, RTS and DTR on.
uart_open:
    call uart_ports
    ld e,a                      ; E = base
    ld a,(cfg_baud)
    add a,a
    ld l,a
    ld h,0
    ld bc,baud_div
    add hl,bc
    ld a,e
    add a,U_LCR
    ld c,a
    ld a,#83                    ; DLAB, 8N1
    out (c),a
    ld c,e
    ld a,(hl)
    out (c),a                   ; divisor low
    inc c
    inc hl
    ld a,(hl)
    out (c),a                   ; divisor high
    ld a,e
    add a,U_LCR
    ld c,a
    ld a,#03                    ; 8N1
    out (c),a
    ld c,e
    inc c
    xor a
    out (c),a                   ; no interrupts
    inc c
    ld a,#07
    out (c),a                   ; FIFOs on, both cleared
    ld a,(ur_mcr)
    ld c,a
    ld a,MCR_RUN
    out (c),a
    ld (ur_mcr_now),a
    ld a,(ur_lsr)                ; clear stale status
    ld c,a
    in a,(c)
    inc c
    in a,(c)
    ret

; rs_drain: received bytes into RXBUF, up to RS_ROUND * 256. BC = count;
; carry set when the drain stopped full, so more is waiting.
rs_drain:
    ld hl,RXBUF
    ld a,(ur_lsr)
    ld d,a
    ld a,(ur_data)
    ld e,a
    ld a,RS_ROUND
    ld (rs_pass),a
.pass:
    ld b,0                      ; 256 bytes
.lp:
    ld c,d
    in a,(c)                    ; line status: bit 0 = data ready
    rrca
    jr nc,.count
    ld c,e
    ini                         ; (HL) = data, HL + 1, B - 1
    jr nz,.lp
    ld a,(rs_pass)
    dec a
    ld (rs_pass),a
    jr nz,.pass
    call .count
    scf
    ret
.count:
    ld bc,RXBUF
    or a
    sbc hl,bc                   ; no borrow: carry clear
    ld b,h
    ld c,l
    ret

; uart_cts: carry set when the far end lets us send (always, unless the
; flow control is RTS/CTS and CTS is off).
uart_cts:
    ld a,(cfg_flow)
    cp FLOW_RTS
    scf
    ret nz
    ld a,(ur_msr)
    ld c,a
    in a,(c)
    and MSR_CTS
    ret z
    scf
    ret

; uart_put: send A once the transmitter has room (about 1.5 s at most).
uart_put:
    ld e,a
    ld a,(ur_lsr)
    ld c,a
    ld hl,0
.wait:
    in a,(c)
    and LSR_THRE
    jr nz,.send
    dec hl
    ld a,h
    or l
    jr nz,.wait
    ret                         ; stuck: drop it
.send:
    ld a,(ur_data)
    ld c,a
    out (c),e
    ret

; uart_rts: A = MCR_RUN or MCR_HOLD, written only when it changes.
uart_rts:
    ld hl,ur_mcr_now
    cp (hl)
    ret z
    ld (hl),a
    ld b,a
    ld a,(ur_mcr)
    ld c,a
    out (c),b
    ret

; uart_close: RTS on again for whatever uses the port next.
uart_close:
    ld a,MCR_RUN
    jr uart_rts
