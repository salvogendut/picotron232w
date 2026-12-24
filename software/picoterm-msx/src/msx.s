; msx.s - MSX-DOS and BIOS glue: slots, keyboard, timer, bell, exit.

; Special keys returned by key_read (typed bytes 128-255 are dropped, so
; these codes are free).
K_UP     equ #80
K_DOWN   equ #81
K_LEFT   equ #82
K_RIGHT  equ #83
K_PGUP   equ #84
K_PGDN   equ #85
K_HOME   equ #86
K_END    equ #87
K_INS    equ #88
K_DEL    equ #89
K_BS     equ #8A
K_SELECT equ #8B
K_F1     equ #8C

; bios_call: call main ROM address IX; AF, BC, DE, HL go through.
bios_call:
    ld iy,(EXPTBL-1)            ; IYh = main ROM slot
    call CALSLT
    ei
    ret

; rom_byte: A = main ROM byte at HL. Keeps BC, DE, HL.
rom_byte:
    push bc
    push de
    ld a,(EXPTBL)
    call RDSLT
    ei
    pop de
    pop bc
    ret

; dos: BDOS function C. A stray CTRL+STOP would make DOS abort the call.
dos:
    push af
    xor a
    ld (INTFLG),a
    pop af
    jp BDOS

; ---------------------------------------------------------------------------
; Start-up checks and the parts of the system PICOTERM changes.

; sys_check: carry set when this is an MSX2 or later with enough TPA;
; otherwise HL = message.
sys_check:
    ld hl,MSXVER
    call rom_byte
    or a
    ld hl,msg_need_msx2
    ret z
    ld hl,(TPATOP)
    ld de,TPA_NEED+512          ; and room for the stack
    or a
    sbc hl,de
    ld hl,msg_need_tpa
    ccf
    ret nc
    ld c,#6F                    ; _DOSVER: DOS 1 leaves B alone
    ld b,0
    call dos
    ld a,b
    cp 2
    ld a,0
    jr c,.dos1
    inc a
.dos1:
    ld (dos2),a
    scf
    ret

; sys_take: clear the function key strings (F1 is read from the keyboard
; matrix) and, on DOS 2, route an abort through sys_restore.
sys_take:
    ld hl,FNKSTR
    ld de,fnk_save
    ld bc,160
    ldir
    ld hl,FNKSTR
    ld b,160
.clr:
    ld (hl),0
    inc hl
    djnz .clr
    ld a,1
    ld (sys_taken),a
    ld a,(dos2)
    or a
    ret z
    ld de,abort_handler
    ld c,#63                    ; _DEFAB
    jp dos

; DOS 2 calls this on CTRL+STOP or an aborted disk error; when it returns,
; DOS ends the program.
abort_handler:
    push af
    push bc
    call sys_restore
    pop bc
    pop af
    ret

; sys_restore: everything back as PICOTERM found it. Safe to call twice.
sys_restore:
    call bell_off
    ld a,(sys_taken)
    or a
    ret z
    xor a
    ld (sys_taken),a
    ld hl,fnk_save
    ld de,FNKSTR
    ld bc,160
    ldir
    call screen_restore
key_flush:
    di
    ld hl,(PUTPNT)
    ld (GETPNT),hl
    ei
    ret

; quit: back to DOS.
quit:
    call sys_restore
    ld c,0
    jp dos

; print_dos: HL = '$'-free NUL-terminated text on the DOS console.
print_dos:
    ld a,(hl)
    or a
    ret z
    push hl
    ld e,a
    ld c,2
    call dos
    pop hl
    inc hl
    jr print_dos

; ---------------------------------------------------------------------------
; Keyboard: the BIOS interrupt handler fills KEYBUF; this reads it directly.

; key_read: carry set and A = key when one is waiting. Control characters
; come through only with CTRL held: without it the MSX codes that share
; their values are the cursor keys, HOME, INS, SELECT and BS.
key_read:
    call fkey_edge
    ld a,K_F1
    ret c
.next:
    di
    ld hl,(GETPNT)
    ld de,(PUTPNT)
    or a
    sbc hl,de
    jr z,.none
    add hl,de
    ld a,(hl)
    inc hl
    ld de,KEYEND
    ex de,hl
    or a
    sbc hl,de
    ex de,hl
    jr nz,.store
    ld hl,KEYBUF
.store:
    ld (GETPNT),hl
    ei
    cp #80
    jr nc,.next                 ; 8-bit characters are not sent
    cp #7F
    jr z,.del
    cp 32
    jr nc,.plain
    ld c,a
    ld a,(NEWKEY+6)
    and 2                       ; CTRL, 0 = pressed
    ld a,c
    jr z,.plain
    cp 1
    jr z,.graph
    ld hl,ctl_keys
.find:
    ld a,(hl)
    or a
    jr z,.ctl                   ; TAB, RETURN, ESC...: as typed
    inc hl
    cp c
    jr z,.hit
    inc hl
    jr .find
.hit:
    ld a,(hl)
    cp K_HOME
    jr nc,.plain
    ld c,a                      ; cursor key: SHIFT makes it PgUp...End
    ld a,(NEWKEY+6)
    rrca
    ld a,c
    jr c,.plain
    add a,K_PGUP-K_UP
.plain:
    scf
    ret
.ctl:
    ld a,c
    scf
    ret
.del:
    ld a,K_DEL
    scf
    ret
.graph:                         ; GRAPH characters: prefix and code
    call .next
    jr key_read
.none:
    ei
    and a
    ret

ctl_keys:
    defb #1E,K_UP, #1F,K_DOWN, #1D,K_LEFT, #1C,K_RIGHT
    defb #0B,K_HOME, #0C,K_END, #12,K_INS, #18,K_SELECT, #08,K_BS
    defb 0

; fkey_edge: carry set when F1 has gone down since the last call.
fkey_edge:
    ld a,(NEWKEY+6)
    cpl
    and #20
    ld hl,f1_prev
    ld c,(hl)
    ld (hl),a
    or a
    ret z
    ld a,c
    or a
    ret nz
    scf
    ret

; wait_key: A = next key; the bell is silenced while waiting.
wait_key:
    call key_read
    ret c
    call bell_service
    ei
    halt
    jr wait_key

; ---------------------------------------------------------------------------
; Timer and bell.

; jiffy_since: HL = JIFFY ticks since (DE).
jiffy_since:
    ld hl,(JIFFY)
    or a
    sbc hl,de
    ret

; bell: 1 kHz on PSG channel A for 3 or 4 frames, without waiting.
bell:
    di
    xor a
    out (PSG_SEL),a
    ld a,112                    ; 111861 Hz / 112
    out (PSG_WR),a
    ld a,1
    out (PSG_SEL),a
    xor a
    out (PSG_WR),a
    ld a,7
    out (PSG_SEL),a
    in a,(PSG_RD)
    and #C0                     ; joystick port directions stay
    or #3E                      ; tone A only
    out (PSG_WR),a
    ld a,8
    out (PSG_SEL),a
    ld a,12
    out (PSG_WR),a
    ei
    ld hl,(JIFFY)
    ld de,4
    add hl,de
    ld (bell_end),hl
    ld a,1
    ld (bell_on),a
    ret

; bell_service: silence the bell once its time is up.
bell_service:
    ld a,(bell_on)
    or a
    ret z
    ld hl,(JIFFY)
    ld de,(bell_end)
    or a
    sbc hl,de
    bit 7,h
    ret nz
bell_off:
    xor a
    ld (bell_on),a
    di
    ld a,8
    out (PSG_SEL),a
    xor a
    out (PSG_WR),a
    ei
    ret
