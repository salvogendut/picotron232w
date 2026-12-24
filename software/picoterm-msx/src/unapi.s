; unapi.s - TCP over the MSX TCP/IP UNAPI (Konamiman's specification 1.1).
;
; The first implementation EXTBIO lists is used, wherever it lives: in a ROM
; (called through CALSLT), in mapped RAM (through the RAM helper's CALL_MAP)
; or in page 3 (called directly). Every buffer passed to it is in page 2.

UN_NONE equ 0
UN_ROM  equ 1
UN_RAM  equ 2
UN_P3   equ 3

TCPIP_GET_IPINFO equ 2
TCPIP_NET_STATE  equ 3
TCPIP_DNS_Q      equ 6
TCPIP_DNS_S      equ 7
TCPIP_TCP_OPEN   equ 13
TCPIP_TCP_CLOSE  equ 14
TCPIP_TCP_ABORT  equ 15
TCPIP_TCP_STATE  equ 16
TCPIP_TCP_SEND   equ 17
TCPIP_TCP_RCV    equ 18
TCPIP_WAIT       equ 29

ERR_OK         equ 0
ERR_NO_NETWORK equ 2
ERR_INV_PARAM  equ 4
ERR_DNS        equ 8
ERR_NO_CONN    equ 11
ERR_BUFFER     equ 13

TCP_ESTABLISHED equ 4
TCP_CLOSE_WAIT  equ 7

; unapi_init: find the implementation; un_kind stays UN_NONE without one.
unapi_init:
    xor a
    ld (un_kind),a
    ld (un_name),a
    ld (un_count),a
    ld a,(HOKVLD)
    rrca
    ret nc                      ; no EXTBIO hook at all
    ld hl,un_ident
    ld de,ARG
    ld bc,7
    ldir
    xor a
    ld b,a
    ld de,#2222
    call EXTBIO
    ld a,b
    ld (un_count),a
    or a
    ret z
    ld a,1
    ld de,#2222
    call EXTBIO
    ld (un_slot),a
    ld a,b
    ld (un_seg),a
    ld (un_entry),hl
    ld (un_jp+1),hl
    ld a,h
    cp #C0
    ld c,UN_P3
    jr nc,.kind
    ld a,b
    inc a
    ld c,UN_ROM
    jr z,.kind                  ; segment FFh: not in mapped RAM
    ld a,#FF                    ; mapped RAM needs the RAM helper
    ld de,#2222
    ld hl,0
    call EXTBIO
    ld a,h
    or l
    ret z
    ld (un_callmap+1),hl        ; CALL_MAP
    inc hl
    inc hl
    inc hl
    ld (un_rdmap+1),hl          ; RD_MAP
    ld c,UN_RAM
.kind:
    ld a,c
    ld (un_kind),a
    xor a                       ; UNAPI_GET_INFO: HL = name
    call unapi_call
    ld (un_ver),bc
    ld de,un_name
    ld b,UN_NAME_MAX
.name:
    call un_read
    cp 32
    jr c,.end
    ld (de),a
    inc de
    inc hl
    djnz .name
.end:
    xor a
    ld (de),a
    ret

; unapi_call: routine A with BC, DE, HL; results as the routine returns
; them. IX and IY are lost; interrupts are enabled on return.
unapi_call:
    push af
    ld a,(un_kind)
    cp UN_ROM
    jr z,.rom
    cp UN_RAM
    jr z,.ram
    pop af
    call un_jp
    ei
    ret
.rom:
    pop af
    ld iy,(un_seg)              ; IYh = slot
    ld ix,(un_entry)
    call CALSLT
    ei
    ret
.ram:
    pop af
    ld iy,(un_seg)              ; IYh = slot, IYl = segment
    ld ix,(un_entry)
    call un_callmap
    ei
    ret

un_jp:      jp 0
un_callmap: jp 0
un_rdmap:   jp 0

; un_read: A = byte at HL in the implementation's memory. Keeps BC, DE, HL.
un_read:
    ld a,h
    cp #C0
    jr nc,.direct
    ld a,(un_kind)
    cp UN_ROM
    jr z,.rom
    cp UN_RAM
    jr z,.ram
.direct:
    ld a,(hl)
    ret
.rom:
    push bc
    push de
    ld a,(un_slot)
    call RDSLT
    ei
    pop de
    pop bc
    ret
.ram:
    push bc
    ld a,(un_seg)
    ld b,a
    ld a,(un_slot)
    call un_rdmap
    pop bc
    ret

; ---------------------------------------------------------------------------
; net_query: network state and local IP address for the menus.
net_query:
    xor a
    ld (net_ip),a
    ld a,#FF
    ld (net_state),a
    ld a,(un_kind)
    or a
    ret z
    ld a,TCPIP_NET_STATE
    call unapi_call
    or a
    jr nz,.ip
    ld a,b
    ld (net_state),a
.ip:
    ld a,TCPIP_GET_IPINFO
    ld b,1                      ; local address
    call unapi_call
    or a
    ret nz
    ld (net_ip),hl
    ld (net_ip+2),de
    ret

; net_wait: let the implementation do its background work.
net_wait:
    ld a,TCPIP_WAIT
    jp unapi_call

; net_resolve: HOSTZ -> address at TCPPAR. Carry set when resolved; else
; HL = message. ESC cancels.
net_resolve:
    ld a,TCPIP_DNS_Q
    ld b,0
    ld hl,HOSTZ
    call unapi_call
    or a
    jr nz,net_error
    ld a,b
    or a
    jr nz,.got                  ; an IP address, or resolved locally
.poll:
    call net_wait
    call esc_pressed
    jr c,.cancel
    ld a,TCPIP_DNS_S
    ld b,0
    call unapi_call
    cp ERR_DNS
    jr z,.dns
    or a
    jr nz,net_error
    ld a,b
    cp 1
    jr z,.poll
    cp 2
    jr z,.got
    ld hl,msg_dns_fail          ; no query: it was lost
    and a
    ret
.got:
    ld (TCPPAR),hl
    ld (TCPPAR+2),de
    scf
    ret
.dns:                           ; B = DNS error
    ld a,b
    cp 3
    ld hl,msg_dns_name
    ret z
    cp 16
    ld hl,msg_dns_time
    ret z
    cp 17
    ret z
    ld hl,msg_dns_fail
    and a
    ret
.cancel:
    ld a,TCPIP_DNS_Q
    ld b,1                      ; abort the query
    call unapi_call
    ld hl,msg_cancelled
    and a
    ret

; net_error: A = UNAPI error -> HL = message, carry clear.
net_error:
    ld hl,unapi_errors
    cp UN_ERR_COUNT
    jr c,.pick
    xor a
.pick:
    call pick_entry
    and a
    ret

; net_open: TCP to the address at TCPPAR, port net_port. Carry set when
; established; else HL = message. ESC cancels; 25-30 s at most.
net_open:
    ld hl,(net_port)
    ld (TCPPAR+4),hl
    ld hl,#FFFF                 ; any local port
    ld (TCPPAR+6),hl
    ld hl,0
    ld (TCPPAR+8),hl            ; default user timeout
    ld (TCPPAR+11),hl           ; no TLS host name
    xor a
    ld (TCPPAR+10),a            ; active, transient, no TLS
    ld a,TCPIP_TCP_OPEN
    ld hl,TCPPAR
    call unapi_call
    cp ERR_NO_CONN
    jr z,net_reason             ; a blocking open that failed: C = reason
    or a
    jp nz,net_error
    ld a,b
    ld (net_conn),a
    ld a,1
    ld (net_open_f),a
    ld hl,(JIFFY)
    ld (net_t0),hl
.poll:
    call net_state_now
    cp ERR_NO_CONN
    jr z,.gone
    or a
    jr nz,.fail
    ld a,b
    cp TCP_ESTABLISHED
    jr z,.ok
    cp TCP_CLOSE_WAIT
    jr z,.ok
    or a                        ; CLOSED with no error code is how some
    jr z,.gone                  ; implementations report a failed open
    call net_wait
    call esc_pressed
    jr c,.cancel
    ld de,(net_t0)
    call jiffy_since
    ld de,1500                  ; 30 s at 50 Hz, 25 s at 60 Hz
    or a
    sbc hl,de
    jr c,.poll
    call net_abort
    ld hl,msg_open_time
    and a
    ret
.ok:
    ld a,1
    ld (send_flags),a           ; PUSH, until refused
    scf
    ret
.gone:
    xor a
    ld (net_open_f),a
    jr net_reason
.fail:
    push af
    call net_abort
    pop af
    jp net_error
.cancel:
    call net_abort
    ld hl,msg_cancelled
    and a
    ret

; net_reason: C = close reason of a connection that never opened -> HL =
; message, carry clear.
net_reason:
    ld a,c
    cp 3                        ; RST: refused
    ld hl,msg_refused
    jr z,.ret
    cp 4                        ; user timeout
    ld hl,msg_open_time
    jr z,.ret
    cp 5                        ; connection establishment timeout
    jr z,.ret
    cp 7                        ; ICMP destination unreachable
    ld hl,msg_unreach
    jr z,.ret
    ld hl,msg_conn_fail
.ret:
    and a
    ret

; net_state_now: TCP_STATE of the connection. A = error, B = state,
; C = close reason (when A = ERR_NO_CONN), HL = bytes waiting.
net_state_now:
    ld a,(net_conn)
    ld b,a
    ld hl,0
    ld a,TCPIP_TCP_STATE
    jp unapi_call

; net_recv: up to RX_MAX bytes into RXBUF. A = error, BC = count.
net_recv:
    ld a,(net_conn)
    ld b,a
    ld de,RXBUF
    ld hl,RX_MAX
    ld a,TCPIP_TCP_RCV
    jp unapi_call

; net_send: TXBUF, tx_len bytes. A = error: ERR_BUFFER keeps the data for
; another try. An implementation without explicit PUSH may refuse the
; flag; then it is dropped.
net_send:
    ld a,(net_conn)
    ld b,a
    ld de,TXBUF
    ld a,(tx_len)
    ld l,a
    ld h,0
    ld a,(send_flags)
    ld c,a
    ld a,TCPIP_TCP_SEND
    call unapi_call
    cp ERR_INV_PARAM
    ret nz
    ld a,(send_flags)
    or a
    ld a,ERR_INV_PARAM
    ret z
    xor a
    ld (send_flags),a
    jr net_send

; net_close / net_abort: end the connection (graceful / reset).
net_close:
    ld a,TCPIP_TCP_CLOSE
    jr net_end
net_abort:
    ld a,TCPIP_TCP_ABORT
net_end:
    ld c,a
    ld a,(net_open_f)
    or a
    ret z
    xor a
    ld (net_open_f),a
    ld a,(net_conn)
    ld b,a
    ld a,c
    jp unapi_call

; esc_pressed: carry set when ESC is among the waiting keys.
esc_pressed:
    call bell_service
.lp:
    call key_read
    ret nc
    cp 27
    jr nz,.lp
    scf
    ret
