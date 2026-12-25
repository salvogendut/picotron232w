; config.s - PICOTERM.CFG: KEY=value lines (CR LF), read at start-up and
; written by W on the configuration page, on the current drive, through
; the CP/M 3 FCB functions in 128-byte records (^Z ends the text).
;
; Keys may come in any order and in either case; unknown keys and lines
; starting with ; or # are ignored. A value out of range keeps the default.

F_OPEN   equ #0F
F_CLOSE  equ #10
F_DELETE equ #13
F_CREATE equ #16
F_READ   equ #14
F_WRITE  equ #15
F_SETDMA equ #1A
CFG_RECS equ CFG_MAX/128

; cfg_fcb: FCB for PICOTERM.CFG on the drive PICOTERM.COM was loaded
; from: CP/M 3 keeps it at 0050h (1 = A:); 0 leaves the current drive.
cfg_fcb:
    ld hl,FCB
    ld b,37
.zero:
    ld (hl),0
    inc hl
    djnz .zero
    ld a,(LOADDRV)
    cp 17
    jr c,.drive
    xor a
.drive:
    ld (FCB),a
    ld hl,cfg_file
    ld de,FCB+1
    ld bc,11
    ldir
    ret

; cfg_records: B records (128 bytes) through BDOS C from CFGTEXT on.
; Returns HL = bytes done and A = 0 when all B went.
cfg_records:
    ld hl,CFGTEXT
.lp:
    push bc
    push hl
    ex de,hl
    ld c,F_SETDMA
    call dos
    pop hl
    pop bc
    push bc
    push hl
    ld de,FCB
    call dos
    pop hl
    pop bc
    or a
    jr nz,.end                  ; end of file, or the disk is full
    ld de,128
    add hl,de
    djnz .lp
.end:
    push af
    ld de,CFGTEXT
    or a
    sbc hl,de
    pop af
    ret

cfg_load:
    call cfg_fcb
    ld de,FCB
    ld c,F_OPEN
    call dos
    inc a
    ret z                       ; no file: the defaults
    ld b,CFG_RECS
    ld c,F_READ
    call cfg_records            ; HL = bytes read
    push hl
    ld de,FCB
    ld c,F_CLOSE
    call dos
    pop hl
    ld de,CFGTEXT
    add hl,de
    ld (hl),0
    ex de,hl
    ; fall through

; cfg_parse: HL = text, NUL-terminated.
cfg_parse:
.line:
    ld a,(hl)
    or a
    ret z
    cp 26
    ret z
    cp 33
    jr nc,.key
    inc hl                      ; blanks and line ends
    jr .line
.key:
    ld de,cfg_names
.try:
    ld a,(de)
    or a
    jr z,.skip                  ; not a key we know
    push hl
    call .match
    jr z,.found
    pop hl
.next:                          ; the next table entry
    ld a,(de)
    inc de
    or a
    jr nz,.next
    inc de
    inc de
    jr .try
.found:
    pop bc                      ; drop the line start
    inc de                      ; DE = address of the setting
    ex de,hl
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    ex de,hl                    ; DE = setting, HL = value
    ld bc,host_buf
    ld a,d
    cp b
    jr nz,.number
    ld a,e
    cp c
    jr nz,.number
    ld b,63
.host:
    ld a,(hl)
    cp 32
    jr c,.hostend
    ld (de),a
    inc de
    inc hl
    djnz .host
.hostend:
    xor a
    ld (de),a
    jr .skip
.number:
    ld c,0
.digit:
    ld a,(hl)
    sub '0'
    cp 10
    jr nc,.numend
    ld b,a
    ld a,c
    cp 26
    jr nc,.big
    add a,a                     ; C * 10 + digit
    ld c,a
    add a,a
    add a,a
    add a,c
    jr c,.big
    add a,b
    jr c,.big
    ld c,a
    inc hl
    jr .digit
.big:
    ld c,#FF                    ; out of range for every setting
    inc hl
    jr .digit
.numend:
    ld a,c
    ld (de),a
.skip:                          ; to the end of the line
    ld a,(hl)
    or a
    ret z
    inc hl
    cp 10
    jr z,.line
    cp 13
    jr z,.line
    jr .skip

; .match: Z set when the key at DE, then '=', starts the text at HL; DE
; then points at the key's terminating 0.
.match:
    ld a,(de)
    or a
    jr z,.eq
    ld a,(hl)
    call to_upper
    ex de,hl
    cp (hl)
    ex de,hl
    ret nz
    inc hl
    inc de
    jr .match
.eq:
    ld a,(hl)
    inc hl
    cp #3D                      ; '='
    ret

; cfg_save: write the settings. Carry set when saved.
cfg_save:
    ld de,CFGTEXT
    ld hl,cfg_names
.entry:
    ld a,(hl)
    or a
    jr z,.write
.name:
    ld a,(hl)
    inc hl
    or a
    jr z,.value
    ld (de),a
    inc de
    jr .name
.value:
    ld a,#3D                    ; '='
    ld (de),a
    inc de
    ld c,(hl)
    inc hl
    ld b,(hl)
    inc hl
    push hl
    ld hl,host_buf
    or a
    sbc hl,bc
    jr z,.host
    ld a,(bc)
    ex de,hl
    call fmt_dec8
    ex de,hl
    jr .eol
.host:
    ld hl,host_buf
.hc:
    ld a,(hl)
    or a
    jr z,.eol
    ld (de),a
    inc hl
    inc de
    jr .hc
.eol:
    ld a,13
    ld (de),a
    inc de
    ld a,10
    ld (de),a
    inc de
    pop hl
    jr .entry
.write:
    ex de,hl                    ; ^Z to the end of the last record
.pad:
    ld (hl),26
    inc hl
    ld a,l
    and 127
    jr nz,.pad
    ld de,CFGTEXT
    or a
    sbc hl,de
    add hl,hl                   ; H = records
    ld a,h
    ld (cfg_len),a
    call cfg_fcb
    ld de,FCB
    ld c,F_DELETE               ; replace the old file, if any
    call dos
    call cfg_fcb
    ld de,FCB
    ld c,F_CREATE
    call dos
    inc a
    ret z                       ; carry clear: could not create
    ld a,(cfg_len)
    ld b,a
    ld c,F_WRITE
    call cfg_records
    push af
    ld de,FCB
    ld c,F_CLOSE
    call dos
    pop bc
    or b                        ; both must be 0
    ret nz
    scf
    ret

; check_config: replace out-of-range settings by the defaults; a theme
; loads its colours. Text and background are 0-15 and differ.
check_config:
    ld hl,cfg_emul
    ld de,cfg_limits
    ld b,CFG_COUNT
.lp:
    ld a,(de)                   ; number of values
    inc de
    cp (hl)
    jr z,.bad
    jr nc,.ok
.bad:
    ld a,(de)
    ld (hl),a
.ok:
    inc de
    inc hl
    djnz .lp
    xor a
    ld (host_buf+63),a
    ld a,(cfg_theme)
    cp 5
    jr c,set_theme
    ld a,(cfg_paper)
    and #F0
    jr nz,.reset
    ld a,(cfg_pen)
    and #F0
    jr nz,.reset
    ld a,(cfg_paper)
    ld b,a
    ld a,(cfg_pen)
    cp b
    ret nz
.reset:
    xor a
    ld (cfg_theme),a
; set_theme: the colours of preset cfg_theme, 0-4.
set_theme:
    ld a,(cfg_theme)
    add a,a
    ld l,a
    ld h,0
    ld de,theme_table
    add hl,de
    ld a,(hl)
    ld (cfg_pen),a
    inc hl
    ld a,(hl)
    ld (cfg_paper),a
    ret
