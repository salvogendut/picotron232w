; c128.s - CP/M 3 and C128 glue: BDOS, keyboard, timers, bell, exit.
;
; PICOTERM runs with interrupts off and reads the keyboard matrix itself
; (CIA1 for the C64 rows, VIC register 2Fh for the C128's extra rows), so
; the cursor keys, F1 and HELP arrive as keys rather than as the control
; codes the CP/M BIOS turns them into. Interrupts come back on only around
; BDOS calls (configuration file, messages, exit).

; Special keys returned by key_read (typed bytes 128-255 are not used, so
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
K_SELECT equ #8B                ; HELP
K_F1     equ #8C

REP_DELAY equ 25                ; frames before a held key repeats
REP_RATE  equ 3                 ; frames between repeats

; dos: BDOS function C, with interrupts on for the duration.
dos:
    ei
    call BDOS
    di
    ret

; ---------------------------------------------------------------------------
; Start-up checks and the parts of the system PICOTERM changes.

; sys_check: carry set when this is CP/M 3 on a C128 with the VDC in 80
; columns and enough TPA; otherwise HL = message.
sys_check:
    ld c,12                     ; version: CP/M 3 returns 3xh
    call BDOS
    ld a,l
    and #F0
    cp #30
    ld hl,msg_need_cpm3
    jr nz,.no
    ld hl,(TPATOP)
    ld de,TPA_NEED+256
    or a
    sbc hl,de
    ld hl,msg_need_tpa
    jr c,.no
    di
    ld a,1                      ; R1: characters displayed per row
    call vdc_get_timed
    ei
    ld hl,msg_need_c128
    jr nc,.no
    cp 80
    jr nz,.no
    scf
    ret
.no:
    and a
    ret

; sys_take: interrupts off for the session; keys already down (the RETURN
; that started PICOTERM) count as old.
sys_take:
    di
    ld a,1
    ld (sys_taken),a
    jp key_flush

; sys_restore: everything back as PICOTERM found it. Safe to call twice.
sys_restore:
    call bell_off
    ld a,(sys_taken)
    or a
    ret z
    xor a
    ld (sys_taken),a
    call screen_restore
.held:                          ; no key down, so none reaches CP/M
    call key_scan
    ld hl,keymat
    ld b,11
    xor a
.any:
    or (hl)
    inc hl
    djnz .any
    jr nz,.held
    ld bc,CIA1
    ld a,#FF
    out (c),a
    ei
    ret

; quit: back to CP/M.
quit:
    call sys_restore
    ld c,0
    jp BDOS

; print_dos: HL = NUL-terminated text on the CP/M console.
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
; Keyboard.

; key_scan: keymat = keys down (1 = pressed): rows 0-7 from CIA1 port A/B,
; rows 8-10 from the C128's K0-K2 lines. Interrupts must be off.
key_scan:
    call frame_tick
    ld hl,keymat
    ld bc,CIA1
    ld d,#FE
    ld e,8
.row:
    out (c),d                   ; port A: one row low
    inc c
    in a,(c)                    ; port B: 0 = pressed
    cpl
    ld (hl),a
    inc hl
    dec c
    rlc d
    dec e
    jr nz,.row
    ld a,#FF
    out (c),a
    ld d,#FE
    ld e,3
.krow:
    ld bc,VIC+#2F
    ld a,d
    or #F8
    out (c),a
    ld bc,CIA1+1
    in a,(c)
    cpl
    ld (hl),a
    inc hl
    rlc d
    dec e
    jr nz,.krow
    ld bc,VIC+#2F
    ld a,#FF
    out (c),a
    ret

; key_latch: every 4th call (about a frame of screen work), scan and
; remember every key seen down, so that a short press during a long screen
; update still counts at the next key_read. Keeps BC, DE, HL.
key_latch:
    ld a,(kl_count)
    dec a
    ld (kl_count),a
    ret nz
    ld a,4
    ld (kl_count),a
    push bc
    push de
    push hl
    call key_scan
    ld hl,keymat
    ld de,keylatch
    ld b,11
.lp:
    ld a,(de)
    or (hl)
    ld (de),a
    inc hl
    inc de
    djnz .lp
    pop hl
    pop de
    pop bc
    ret

; key_read: carry set and A = key when one has been pressed (or repeats).
; One new key is taken per call; others pressed at the same time stay new
; for the next call.
key_read:
    call key_scan
    ld hl,keylatch              ; and the keys key_latch saw meanwhile
    ld de,keymat
    ld b,11
.merge:
    ld a,(de)
    or (hl)
    ld (de),a
    ld (hl),0
    inc hl
    inc de
    djnz .merge
    ld a,(keymat+7)             ; C=: caps lock, toggled on its press
    and #20
    ld hl,cbm_prev
    ld c,(hl)
    ld (hl),a
    jr z,.nocbm
    ld a,c
    or a
    jr nz,.nocbm
    ld a,(caps)
    xor 1
    ld (caps),a
.nocbm:
    ld hl,keymat                ; first key down now but not before
    ld de,keyprev
    ld ix,key_mods
    ld c,0                      ; C = row * 8
.find:
    ld a,(de)
    cpl
    and (hl)
    ld b,a
    ld a,(ix+0)
    cpl
    and b
    jr nz,.new
    inc hl
    inc de
    inc ix
    ld a,c
    add a,8
    ld c,a
    cp 88
    jr c,.find
    call .settle                ; nothing new: forget released keys
    jp .repeat
.new:                           ; A = new bits of row C/8, (DE) = prev
    ld b,#01
.bit:
    rrca
    jr c,.got
    rlc b
    inc c
    jr .bit
.got:
    ld a,(de)
    or b
    ld (de),a                   ; this key is no longer new
    call .settle
    ld a,c
    ld (rep_key),a
    ld a,(frames)
    add a,REP_DELAY
    ld (rep_due),a
    ld a,c
    jp key_xlate
.repeat:                        ; the last key, still held, may repeat
    ld a,(rep_key)
    cp #FF
    jr z,.none
    call key_down
    jr z,.stop
    ld a,(rep_due)
    ld b,a
    ld a,(frames)
    sub b
    jp m,.none                  ; not due yet
    ld a,(frames)
    add a,REP_RATE
    ld (rep_due),a
    ld a,(rep_key)
    cp 4                        ; F1 (the menu) never repeats
    jr z,.none
    cp 64                       ; nor HELP
    jr z,.none
    jp key_xlate
.stop:
    ld a,#FF
    ld (rep_key),a
.none:
    and a
    ret
; .settle: keyprev keeps only keys still down. Keeps BC.
.settle:
    ld hl,keymat
    ld de,keyprev
    push bc
    ld b,11
.st:
    ld a,(de)
    and (hl)
    ld (de),a
    inc hl
    inc de
    djnz .st
    pop bc
    ret

; key_down: A = key index; Z clear when it is down in keymat.
key_down:
    push af
    rrca
    rrca
    rrca
    and 15
    ld l,a
    ld h,0
    ld de,keymat
    add hl,de
    pop af
    and 7
    ld b,a
    ld a,1
    jr z,.m
.ms:
    add a,a
    djnz .ms
.m:
    and (hl)
    ret

; key_xlate: A = key index -> carry set and A = code, or carry clear for a
; key that sends nothing. Modifiers: CTRL, then SHIFT, then caps lock.
key_xlate:
    ld e,a
    ld d,0
    ld a,(keymat+7)
    and 4                       ; CTRL
    ld hl,key_ctrl
    jr nz,.look
    ld a,(keymat+1)
    and #80                     ; left SHIFT
    ld b,a
    ld a,(keymat+6)
    and #10                     ; right SHIFT
    or b
    ld hl,key_shift
    jr nz,.look
    ld hl,key_plain
    add hl,de
    ld a,(hl)
    or a
    ret z
    cp 'a'
    jr c,.ok
    cp 'z'+1
    jr nc,.ok
    ld c,a
    ld a,(caps)
    or a
    ld a,c
    jr z,.ok
    sub 32
.ok:
    scf
    ret
.look:
    add hl,de
    ld a,(hl)
    or a
    ret z
    scf
    ret

; key_flush: forget keys already down (they count as old).
key_flush:
    ld hl,keylatch
    ld b,11
.clr:
    ld (hl),0
    inc hl
    djnz .clr
    call key_scan
    ld hl,keymat
    ld de,keyprev
    ld bc,11
    ldir
    ld a,#FF
    ld (rep_key),a
    ret

; wait_key: A = next key.
wait_key:
    call key_read
    ret c
    call bell_service
    jr wait_key

; ---------------------------------------------------------------------------
; Timers. frames counts VIC frames by watching the raster line wrap (as
; often as it is looked at: good enough for key repeat). tod_now reads
; CIA1's time of day clock, which CP/M keeps running.

frame_tick:
    ld bc,VIC+#11
    in a,(c)
    rlca
    ld a,0
    rla                         ; A = raster line bit 8
    ld h,a
    inc c
    in a,(c)
    ld l,a                      ; HL = raster line
    ld de,(last_line)
    ld (last_line),hl
    or a
    sbc hl,de
    ret nc
    ld hl,frames
    inc (hl)
    ret

; tod_now: HL = tenths of a second within the hour (0-35999). Reading the
; hours latches the clock; reading the tenths releases it.
tod_now:
    ld bc,CIA1+#0B
    in a,(c)
    dec c
    in a,(c)                    ; minutes, BCD
    call bcd_bin
    ld l,a
    ld h,0
    add hl,hl                   ; * 4
    add hl,hl
    ld d,h
    ld e,l
    add hl,hl                   ; * 64 - * 4 = * 60
    add hl,hl
    add hl,hl
    add hl,hl
    or a
    sbc hl,de
    dec c
    in a,(c)                    ; seconds, BCD
    call bcd_bin
    ld e,a
    ld d,0
    add hl,de
    add hl,hl                   ; * 10
    ld d,h
    ld e,l
    add hl,hl
    add hl,hl
    add hl,de
    dec c
    in a,(c)                    ; tenths
    and 15
    ld e,a
    ld d,0
    add hl,de
    ret

; tod_since: HL = tenths of a second since DE (a tod_now value).
tod_since:
    push de
    call tod_now
    pop de
    or a
    sbc hl,de
    ret nc
    ld de,36000
    add hl,de
    ret

; bcd_bin: A = BCD 00-99 -> binary. Keeps BC, DE, HL.
bcd_bin:
    push bc
    ld b,a
    and #0F
    ld c,a
    ld a,b
    rrca
    rrca
    rrca
    rrca
    and #0F
    ld b,a
    add a,a
    add a,a
    add a,b
    add a,a                     ; tens * 10
    add a,c
    pop bc
    ret

; ---------------------------------------------------------------------------
; Bell: a short 1 kHz triangle on SID voice 1. The envelope decays to
; silence by itself; the gate is lowered again before the next ring.

bell:
    ld hl,sid_bell
.lp:
    ld a,(hl)
    cp #FF
    ret z
    inc hl
    ld c,a
    ld b,hi(SID)
    ld a,(hl)
    inc hl
    out (c),a
    jr .lp

bell_service:
    ret

bell_off:
    ld bc,SID+4
    ld a,#10                    ; triangle, gate off
    out (c),a
    ret

sid_bell:
    defb #04,#10                ; gate off first: retrigger
    defb #00,#84,#01,#42        ; 1 kHz (PAL clock; NTSC is 4% higher)
    defb #05,#06,#06,#00        ; attack 2 ms, decay 204 ms, no sustain
    defb #18,#0F                ; volume 15
    defb #04,#11                ; triangle, gate on
    defb #FF
